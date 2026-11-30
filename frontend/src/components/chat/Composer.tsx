import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  FileText,
  Image as ImageIcon,
  Paperclip,
  Square,
  Video,
  X,
  Zap,
} from "lucide-react";
import { useAuthStatus } from "../../hooks/useAppQueries";
import { useModels } from "../../hooks/useModels";
import { useAppStore } from "../../store/useAppStore";
import { cn, estimateTokens } from "../../lib/utils";
import type { AttachmentItem, ReasoningMode } from "../../types/api";
import { ModelSelector } from "./ModelSelector";

interface ComposerProps {
  isStreaming: boolean;
  onSend: (prompt: string, attachments: AttachmentItem[]) => void;
  onStop: () => void;
  selectedModel: { provider_id: string; model_id: string };
  onModelChange: (next: { provider_id: string; model_id: string }) => void;
  initialText?: string;
}

const MODE_OPTIONS: { id: ReasoningMode; label: string; mult: number; title: string }[] = [
  { id: "standard", label: "Standard", mult: 1.0, title: "Balanced speed & depth (1x credits)" },
  { id: "max", label: "Max", mult: 1.5, title: "Deeper analysis & longer output (1.5x credits)" },
  { id: "ultra_max", label: "Ultra Max", mult: 2.0, title: "Maximum rigor & reasoning (2x credits)" },
];

export function Composer({
  isStreaming,
  onSend,
  onStop,
  selectedModel,
  onModelChange,
  initialText = "",
}: ComposerProps) {
  const [text, setText] = useState(initialText);
  const [attachments, setAttachments] = useState<AttachmentItem[]>([]);
  const [mediaMode, setMediaMode] = useState<"none" | "image" | "video">("none");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const { reasoningMode, setReasoningMode } = useAppStore();
  const { data: catalogue } = useModels();
  const { data: auth } = useAuthStatus();

  const activeModelMeta = (catalogue?.models ?? []).find(
    (m) =>
      m.provider_id === selectedModel.provider_id && m.model_id === selectedModel.model_id
  );
  const supportsImages =
    selectedModel.model_id === "auto" || Boolean(activeModelMeta?.capabilities.image_input);

  const isFreeModel =
    activeModelMeta?.credit_cost === 0 ||
    activeModelMeta?.model_name === "Atomic AI" ||
    selectedModel.model_id === "gemini-3-flash-preview";
  const baseCost = isFreeModel ? 0 : (activeModelMeta?.credit_cost ?? 60);
  const activeModeMeta = MODE_OPTIONS.find((m) => m.id === reasoningMode) ?? MODE_OPTIONS[0];
  const estimatedCredits = isFreeModel ? 0 : Math.round(baseCost * activeModeMeta.mult);

  useEffect(() => {
    if (initialText) setText(initialText);
  }, [initialText]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [text]);

  const handleSubmit = () => {
    const trimmed = text.trim();
    if ((!trimmed && attachments.length === 0) || isStreaming) return;
    let finalPrompt = trimmed;
    const isImageGeneration = mediaMode === "image" || Boolean(activeModelMeta?.capabilities.image_generation);
    const isVideoGeneration = mediaMode === "video" || Boolean(activeModelMeta?.capabilities.video_generation);
    if (isImageGeneration && trimmed && !trimmed.toLowerCase().startsWith("[image]")) {
      finalPrompt = `[image] ${trimmed}`;
    } else if (isVideoGeneration && trimmed && !trimmed.toLowerCase().startsWith("[video]")) {
      finalPrompt = `[video] ${trimmed}`;
    }
    onSend(finalPrompt || "Analyze the attached files.", attachments);
    setText("");
    setAttachments([]);
    setMediaMode("none");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) {
      return;
    }
    const isEnter = e.key === "Enter" || e.code === "Enter" || e.keyCode === 13;
    if (isEnter && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFilesSelected = async (files: FileList | null) => {
    if (!files) return;
    const next: AttachmentItem[] = [];
    for (const file of Array.from(files).slice(0, 5)) {
      if (file.type.startsWith("image/")) {
        const dataUrl = await new Promise<string>((resolve) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result || ""));
          reader.readAsDataURL(file);
        });
        next.push({ name: file.name, mime_type: file.type, data_url: dataUrl });
      } else {
        const contentText = await file.text();
        next.push({
          name: file.name,
          mime_type: file.type || "text/plain",
          content_text: contentText.slice(0, 60_000),
        });
      }
    }
    setAttachments((prev) => [...prev, ...next]);
  };

  const tokenEstimate = estimateTokens(text);

  return (
    <div className="mx-auto w-full max-w-3xl px-3 pb-4 pt-2 sm:px-6">
      <div className="relative rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] shadow-sm transition-colors focus-within:border-[var(--border-strong)]">
        {/* Attachments strip */}
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 border-b border-[var(--border-subtle)] px-3.5 py-2.5">
            {attachments.map((att, idx) => (
              <div
                key={`${att.name}-${idx}`}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-secondary)] px-2.5 py-1 text-xs text-[var(--text-primary)]"
              >
                {att.data_url ? (
                  <ImageIcon className="h-3.5 w-3.5 text-[var(--accent)]" />
                ) : (
                  <FileText className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
                )}
                <span className="max-w-[140px] truncate">{att.name}</span>
                <button
                  type="button"
                  onClick={() => setAttachments((a) => a.filter((_, i) => i !== idx))}
                  className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                  aria-label={`Remove ${att.name}`}
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Media mode banner */}
        {mediaMode !== "none" && (
          <div className="flex items-center gap-1.5 px-4 pt-2.5">
            <div className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--accent)]/30 bg-[var(--accent-soft)] px-2.5 py-1 text-xs font-medium text-[var(--accent-text)]">
              {mediaMode === "image" ? (
                <ImageIcon className="h-3.5 w-3.5" />
              ) : (
                <Video className="h-3.5 w-3.5" />
              )}
              <span>{mediaMode === "image" ? "Image Mode" : "Video Mode"}</span>
              <button
                type="button"
                onClick={() => setMediaMode("none")}
                className="ml-1 text-[var(--accent-text)] hover:opacity-75 cursor-pointer"
                aria-label="Cancel media mode"
              >
                <X className="h-3 w-3" />
              </button>
            </div>
          </div>
        )}

        {/* Multiline Input */}
        <textarea
          ref={textareaRef}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={
            mediaMode === "image" || activeModelMeta?.capabilities.image_generation
              ? "Describe the image you want to generate..."
              : mediaMode === "video" || activeModelMeta?.capabilities.video_generation
                ? "Describe the video you want to generate..."
                : "Message ATOMIC AI..."
          }
          aria-label="Message input"
          className="w-full resize-none bg-transparent px-4 pt-3.5 pb-2 text-[15px] leading-6 text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
        />

        {/* Bottom Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-2.5 pt-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept={supportsImages ? ".txt,.md,.json,.py,.ts,.tsx,.js,.csv,image/*" : ".txt,.md,.json,.py,.ts,.tsx,.js,.csv"}
              className="hidden"
              onChange={(e) => {
                handleFilesSelected(e.target.files);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              title={supportsImages ? "Attach file or image" : "Attach text or code file"}
              aria-label="Attach file"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <Paperclip className="h-4 w-4" />
            </button>

            {/* Quick Media Generation Buttons (Image & Video) */}
            <div
              role="group"
              aria-label="Media generation modes"
              className="inline-flex items-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-0.5"
            >
              <button
                type="button"
                disabled={isStreaming}
                onClick={() => {
                  setMediaMode((prev) => (prev === "image" ? "none" : "image"));
                  textareaRef.current?.focus();
                }}
                title="Generate image with AI (Free)"
                aria-label="Generate image"
                className={cn(
                  "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50",
                  mediaMode === "image"
                    ? "bg-[var(--accent-soft)] text-[var(--accent-text)] font-semibold"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                )}
              >
                <ImageIcon className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Image</span>
              </button>

              <button
                type="button"
                disabled={isStreaming}
                onClick={() => {
                  setMediaMode((prev) => (prev === "video" ? "none" : "video"));
                  textareaRef.current?.focus();
                }}
                title="Generate video with AI (Free)"
                aria-label="Generate video"
                className={cn(
                  "inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50",
                  mediaMode === "video"
                    ? "bg-[var(--accent-soft)] text-[var(--accent-text)] font-semibold"
                    : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                )}
              >
                <Video className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Video</span>
              </button>
            </div>

            <ModelSelector
              value={selectedModel}
              onChange={onModelChange}
              disabled={isStreaming}
            />

            {/* Standard / Max / Ultra Max Mode Effect */}
            <div
              role="group"
              aria-label="Model effort mode"
              className="inline-flex items-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-0.5"
            >
              {MODE_OPTIONS.map((mode) => {
                const active = reasoningMode === mode.id;
                return (
                  <button
                    key={mode.id}
                    type="button"
                    disabled={isStreaming}
                    title={mode.title}
                    onClick={() => setReasoningMode(mode.id)}
                    className={cn(
                      "inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer disabled:opacity-50",
                      active
                        ? "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                        : "text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                    )}
                  >
                    {mode.id !== "standard" && <Zap className="h-3 w-3" />}
                    <span>{mode.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <span className="hidden text-[11px] text-[var(--text-muted)] sm:inline">
              {auth?.is_unlimited
                ? "Unlimited"
                : isFreeModel
                ? "Free · 0 cr"
                : `~${estimatedCredits} cr`}
              {text.length > 0 ? ` · ${tokenEstimate} tok` : ""}
            </span>

            {isStreaming ? (
              <button
                type="button"
                onClick={onStop}
                aria-label="Stop generation"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[var(--text-primary)] px-3 text-xs font-medium text-[var(--bg-primary)] hover:opacity-90 cursor-pointer"
              >
                <Square className="h-3 w-3 fill-current" />
                <span>Stop</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={handleSubmit}
                disabled={!text.trim() && attachments.length === 0}
                aria-label="Send message"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-[var(--accent)] text-white hover:bg-[var(--accent-hover)] disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer"
              >
                <ArrowUp className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
      <p className="mt-1.5 text-center text-[11px] text-[var(--text-muted)]">
        {catalogue && catalogue.models.length === 0 ? (
          <span className="text-[var(--warning)] font-medium">
            ⚠️ No AI provider keys detected. Configure provider API keys in server/Vercel settings or sign in as Owner.
          </span>
        ) : auth?.is_unlimited ? (
          "Owner Unlimited Mode active · Verified free models"
        ) : (
          `${auth?.credits_remaining_today?.toLocaleString() ?? "5,000"} / ${auth?.daily_credit_limit?.toLocaleString() ?? "5,000"} daily credits remaining`
        )}
      </p>
    </div>
  );
}
