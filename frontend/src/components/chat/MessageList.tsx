import { useState } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  Edit3,
  FastForward,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import type { PendingArtifactState } from "../../hooks/useChatStream";
import { useModels } from "../../hooks/useModels";
import { formatTimestamp } from "../../lib/utils";
import type { ArtifactItem, ChatMessage, NormalizedApiError } from "../../types/api";
import { Badge } from "../ui/Badge";
import { ArtifactLoadingCard, ArtifactPreviewCard } from "./ArtifactPreviewCard";
import { MarkdownRenderer } from "./MarkdownRenderer";

interface MessageListProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  pendingUserContent: string | null;
  pendingAssistantContent: string;
  pendingArtifact?: PendingArtifactState | null;
  completedArtifact?: ArtifactItem | null;
  activeModelName: string | null;
  activeProviderName: string | null;
  autoReason: string | null;
  error: NormalizedApiError | null;
  onEditMessage: (messageId: string, newContent: string) => void;
  onRegenerate: () => void;
  onContinue: () => void;
  onRetryAfterError: () => void;
}

export function MessageList({
  messages,
  isStreaming,
  pendingUserContent,
  pendingAssistantContent,
  pendingArtifact,
  completedArtifact,
  activeModelName,
  activeProviderName,
  autoReason,
  error,
  onEditMessage,
  onRegenerate,
  onContinue,
  onRetryAfterError,
}: MessageListProps) {
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const { data: catalogue } = useModels();

  const resolveModelName = (providerId: string | null, modelId: string | null) => {
    if (!modelId) return null;
    const match = (catalogue?.models ?? []).find(
      (m) => m.model_id === modelId && (!providerId || m.provider_id === providerId)
    );
    if (match) return match.model_name;
    return modelId.includes("/") ? modelId.split("/")[1].replace(/:free$/i, "") : modelId;
  };

  const handleCopy = async (id: string, text: string) => {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1600);
  };

  const startEdit = (msg: ChatMessage) => {
    setEditingId(msg.id);
    setEditDraft(msg.content);
  };

  const submitEdit = (msgId: string) => {
    if (!editDraft.trim()) return;
    setEditingId(null);
    onEditMessage(msgId, editDraft.trim());
  };

  const lastAssistantId = [...messages].reverse().find((m) => m.role === "assistant")?.id;

  return (
    <div className="mx-auto w-full max-w-3xl space-y-6 px-4 py-6 sm:px-6">
      {messages.map((msg) => {
        const isUser = msg.role === "user";
        const isLastAssistant = msg.id === lastAssistantId && !isStreaming;

        return (
          <article
            key={msg.id}
            className={isUser ? "flex flex-col items-end" : "flex flex-col items-start"}
          >
            {isUser ? (
              <div className="max-w-[85%] rounded-2xl bg-[var(--bg-user-bubble)] px-4 py-3 text-[15px] leading-6 text-[var(--text-primary)]">
                {editingId === msg.id ? (
                  <div className="min-w-[260px] space-y-2">
                    <textarea
                      value={editDraft}
                      onChange={(e) => setEditDraft(e.target.value)}
                      rows={3}
                      className="w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-elevated)] p-2 text-sm focus:outline-none"
                    />
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded-md px-2.5 py-1 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={() => submitEdit(msg.id)}
                        className="rounded-md bg-[var(--accent)] px-2.5 py-1 text-xs font-medium text-white cursor-pointer"
                      >
                        Save & Resend
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    <div className="whitespace-pre-wrap">{msg.content}</div>
                    {msg.attachments && msg.attachments.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {msg.attachments.map((a, idx) => (
                          <Badge key={idx} variant="neutral">
                            {a.name}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            ) : (
              <div className="w-full">
                <div className="mb-1.5 flex flex-wrap items-center gap-2 text-xs text-[var(--text-muted)]">
                  <span className="font-semibold text-[var(--text-primary)]">ATOMIC AI</span>
                  {msg.model_id && (
                    <Badge variant="neutral">
                      {resolveModelName(msg.provider_id, msg.model_id)}
                    </Badge>
                  )}
                  <span>{formatTimestamp(msg.created_at)}</span>
                </div>

                <MarkdownRenderer content={msg.content} />

                {msg.attachments &&
                  !(msg.artifact && (msg.artifact.project_type === "image" || msg.artifact.project_type === "video")) &&
                  msg.attachments.some(
                    (a) =>
                      a.data_url &&
                      (a.mime_type?.startsWith("image/") || a.mime_type?.startsWith("video/"))
                  ) && (
                    <div className="mt-3 space-y-3">
                      {msg.attachments.map((att, idx) => {
                        if (!att.data_url) return null;
                        if (att.mime_type?.startsWith("image/")) {
                          return (
                            <div
                              key={idx}
                              className="overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] max-w-lg"
                            >
                              <img
                                src={att.data_url}
                                alt={att.name || "Generated image"}
                                className="w-full h-auto max-h-[480px] object-contain bg-black/5"
                              />
                              <div className="flex items-center justify-between border-t border-[var(--border-subtle)] px-3 py-2 text-xs text-[var(--text-secondary)]">
                                <span className="truncate">{att.name || "generated-image.jpg"}</span>
                                <a
                                  href={att.data_url}
                                  download={att.name || "atomic-image.jpg"}
                                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium text-[var(--accent)] hover:bg-[var(--bg-hover)]"
                                >
                                  <Download className="h-3.5 w-3.5" />
                                  Download
                                </a>
                              </div>
                            </div>
                          );
                        }
                        if (att.mime_type?.startsWith("video/")) {
                          return (
                            <div
                              key={idx}
                              className="overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] max-w-lg"
                            >
                              <video
                                src={att.data_url}
                                controls
                                playsInline
                                loop
                                className="w-full h-auto max-h-[480px] bg-black"
                              />
                              <div className="flex items-center justify-between border-t border-[var(--border-subtle)] px-3 py-2 text-xs text-[var(--text-secondary)]">
                                <span className="truncate">{att.name || "generated-video.mp4"}</span>
                                <a
                                  href={att.data_url}
                                  download={att.name || "atomic-video.mp4"}
                                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 font-medium text-[var(--accent)] hover:bg-[var(--bg-hover)]"
                                >
                                  <Download className="h-3.5 w-3.5" />
                                  Download
                                </a>
                              </div>
                            </div>
                          );
                        }
                        return null;
                      })}
                    </div>
                  )}

                {msg.artifact && <ArtifactPreviewCard artifact={msg.artifact} />}

                {msg.error_message && (
                  <div className="mt-2 text-xs text-[var(--warning)]">{msg.error_message}</div>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-[var(--text-muted)]">
                  <button
                    type="button"
                    onClick={() => handleCopy(msg.id, msg.content)}
                    className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                    aria-label="Copy response"
                  >
                    {copiedId === msg.id ? (
                      <Check className="h-3.5 w-3.5 text-[var(--success)]" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                    <span>{copiedId === msg.id ? "Copied" : "Copy"}</span>
                  </button>

                  {isLastAssistant && (
                    <>
                      <button
                        type="button"
                        onClick={onRegenerate}
                        className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                      >
                        <RotateCcw className="h-3.5 w-3.5" />
                        <span>Regenerate</span>
                      </button>
                      <button
                        type="button"
                        onClick={onContinue}
                        className="inline-flex items-center gap-1 rounded-md px-2 py-1 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                      >
                        <FastForward className="h-3.5 w-3.5" />
                        <span>Continue</span>
                      </button>
                    </>
                  )}

                  {msg.token_usage && msg.token_usage.total_tokens > 0 && (
                    <span className="ml-auto font-mono text-[11px]">
                      {msg.token_usage.total_tokens} tokens
                    </span>
                  )}
                </div>
              </div>
            )}

            {isUser && editingId !== msg.id && (
              <div className="mt-1 flex items-center gap-2 text-[11px] text-[var(--text-muted)]">
                <span>{formatTimestamp(msg.created_at)}</span>
                <button
                  type="button"
                  onClick={() => startEdit(msg)}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
                  aria-label="Edit message"
                >
                  <Edit3 className="h-3 w-3" />
                  <span>Edit</span>
                </button>
              </div>
            )}
          </article>
        );
      })}

      {/* Optimistic pending user prompt when starting a new conversation */}
      {(isStreaming || (error && pendingUserContent)) &&
        pendingUserContent &&
        !messages.some((m) => m.role === "user" && m.content === pendingUserContent) && (
          <div className="flex flex-col items-end">
            <div className="max-w-[85%] rounded-2xl bg-[var(--bg-user-bubble)] px-4 py-3 text-[15px] leading-6 text-[var(--text-primary)] whitespace-pre-wrap">
              {pendingUserContent}
            </div>
          </div>
        )}

      {/* Streaming or persistent pending/failed/completed generation card */}
      {(isStreaming ||
        pendingArtifact?.status === "failed" ||
        (completedArtifact && !messages.some((m) => m.artifact?.id === completedArtifact.id))) && (
        <div className="w-full" aria-live="polite">
          <div className="mb-1.5 flex flex-wrap items-center gap-2 text-xs text-[var(--text-muted)]">
            <span className="font-semibold text-[var(--text-primary)]">ATOMIC AI</span>
            {(activeModelName || activeProviderName) && (
              <Badge variant="accent">
                <Sparkles className="h-3 w-3" />
                {activeModelName || "Routing..."}
              </Badge>
            )}
          </div>
          {autoReason && (
            <p className="mb-2 text-[11px] text-[var(--text-muted)]">{autoReason}</p>
          )}
          <div className="text-[15px] leading-7">
            {pendingAssistantContent ? (
              <>
                <MarkdownRenderer content={pendingAssistantContent} />
                {isStreaming && !pendingArtifact && (
                  <span className="streaming-cursor" aria-hidden="true" />
                )}
              </>
            ) : isStreaming && !pendingArtifact && !completedArtifact ? (
              <span className="inline-flex items-center gap-2 text-sm text-[var(--text-muted)]">
                Generating response
                <span className="streaming-cursor" aria-hidden="true" />
              </span>
            ) : null}
            {pendingArtifact && (!completedArtifact || pendingArtifact.status === "failed") && (
              <ArtifactLoadingCard
                projectType={pendingArtifact.project_type}
                status={pendingArtifact.status}
                stage={pendingArtifact.stage}
                aspectRatio={pendingArtifact.aspect_ratio}
                dimensions={pendingArtifact.dimensions}
                errorMessage={pendingArtifact.errorMessage}
                onRetry={onRetryAfterError}
              />
            )}
            {completedArtifact &&
              !messages.some((m) => m.artifact?.id === completedArtifact.id) && (
                <ArtifactPreviewCard artifact={completedArtifact} />
              )}
          </div>
        </div>
      )}

      {/* Normalized Error Notification */}
      {error && (
        <div
          role="alert"
          className="flex items-start justify-between gap-3 rounded-xl border border-[var(--danger)]/30 bg-red-500/5 p-3.5 text-sm text-[var(--text-primary)]"
        >
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[var(--danger)]" />
            <div>
              <div className="font-medium">Generation stopped</div>
              <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{error.message}</p>
            </div>
          </div>
          {error.retryable && (
            <button
              type="button"
              onClick={onRetryAfterError}
              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-medium hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <RotateCcw className="h-3 w-3" />
              Retry
            </button>
          )}
        </div>
      )}
    </div>
  );
}
