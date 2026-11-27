import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  FileText,
  Image as ImageIcon,
  Paperclip,
  SlidersHorizontal,
  Square,
  X,
} from "lucide-react";
import { useModels } from "../../hooks/useModels";
import { useAppStore } from "../../store/useAppStore";
import { cn, estimateTokens } from "../../lib/utils";
import type { AttachmentItem } from "../../types/api";
import { ModelSelector } from "./ModelSelector";

interface ComposerProps {
  isStreaming: boolean;
  onSend: (prompt: string, attachments: AttachmentItem[]) => void;
  onStop: () => void;
  selectedModel: { provider_id: string; model_id: string };
  onModelChange: (next: { provider_id: string; model_id: string }) => void;
  initialText?: string;
}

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
  const [toolsOpen, setToolsOpen] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const { temperature, maxTokens, jsonMode, setTemperature, setMaxTokens, setJsonMode } =
    useAppStore();
  const { data: catalogue } = useModels();

  const activeModelMeta = (catalogue?.models ?? []).find(
    (m) =>
      m.provider_id === selectedModel.provider_id && m.model_id === selectedModel.model_id
  );
  const supportsImages =
    selectedModel.model_id === "auto" || Boolean(activeModelMeta?.capabilities.image_input);
  const supportsJson =
    selectedModel.model_id === "auto" || Boolean(activeModelMeta?.capabilities.structured_json);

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
    onSend(trimmed || "Analyze the attached files.", attachments);
    setText("");
    setAttachments([]);
    if (textareaRef.current) textareaRef.current.style.height = "auto";
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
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

        {/* Multiline Input */}
        <textarea
          ref={textareaRef}
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Message ATOMIC AI..."
          aria-label="Message input"
          className="w-full resize-none bg-transparent px-4 pt-3.5 pb-2 text-[15px] leading-6 text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none"
        />

        {/* Bottom Toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-3 pb-2.5 pt-1">
          <div className="flex items-center gap-1.5">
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
              title={supportsImages ? "Attach file or image" : "Attach text or code file (selected model does not support images)"}
              aria-label="Attach file"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
            >
              <Paperclip className="h-4 w-4" />
            </button>

            <ModelSelector
              value={selectedModel}
              onChange={onModelChange}
              disabled={isStreaming}
            />

            {/* Tools / Generation Parameters Popover */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setToolsOpen((o) => !o)}
                aria-expanded={toolsOpen}
                aria-label="Generation tools and parameters"
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-lg px-2 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer",
                  (jsonMode || temperature !== 0.7 || maxTokens !== null) &&
                    "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                )}
              >
                <SlidersHorizontal className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">Tools</span>
              </button>

              {toolsOpen && (
                <div className="absolute bottom-full left-0 z-40 mb-2 w-72 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 shadow-lg">
                  <div className="mb-3 flex items-center justify-between">
                    <span className="text-xs font-semibold text-[var(--text-primary)]">
                      Model Parameters
                    </span>
                    <button
                      type="button"
                      onClick={() => setToolsOpen(false)}
                      className="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  <div className="space-y-3 text-xs">
                    <div>
                      <div className="mb-1 flex justify-between text-[var(--text-secondary)]">
                        <span>Temperature</span>
                        <span className="font-mono">{temperature.toFixed(1)}</span>
                      </div>
                      <input
                        type="range"
                        min="0"
                        max="1.5"
                        step="0.1"
                        value={temperature}
                        onChange={(e) => setTemperature(parseFloat(e.target.value))}
                        className="w-full accent-[var(--accent)]"
                      />
                    </div>

                    <div>
                      <label className="mb-1 block text-[var(--text-secondary)]">
                        Max Output Tokens (optional)
                      </label>
                      <input
                        type="number"
                        min={64}
                        max={32768}
                        placeholder="Provider default"
                        value={maxTokens ?? ""}
                        onChange={(e) =>
                          setMaxTokens(e.target.value ? Number(e.target.value) : null)
                        }
                        className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-2.5 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                      />
                    </div>

                    <div className="flex items-center justify-between pt-1">
                      <div>
                        <div className="font-medium text-[var(--text-primary)]">JSON Output Mode</div>
                        <div className="text-[11px] text-[var(--text-muted)]">
                          {supportsJson
                            ? "Enforce structured JSON response"
                            : "Not supported by selected model"}
                        </div>
                      </div>
                      <input
                        type="checkbox"
                        disabled={!supportsJson}
                        checked={supportsJson && jsonMode}
                        onChange={(e) => setJsonMode(e.target.checked)}
                        className="h-4 w-4 accent-[var(--accent)]"
                      />
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            {text.length > 0 && (
              <span className="hidden text-[11px] text-[var(--text-muted)] sm:inline">
                {text.length} chars · ~{tokenEstimate} tokens
              </span>
            )}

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
        ATOMIC AI enforces zero-cost model routing. Verify important code and facts.
      </p>
    </div>
  );
}
