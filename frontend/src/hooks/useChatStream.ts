import { useCallback, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { streamChatCompletion, type ArtifactLifecycleStatus } from "../lib/api-client";
import type {
  ArtifactItem,
  AttachmentItem,
  ConversationDetail,
  NormalizedApiError,
  TokenUsage,
} from "../types/api";

export interface PendingArtifactState {
  project_type: "website" | "game" | "application" | "image" | "video";
  status: ArtifactLifecycleStatus;
  stage: string;
  aspect_ratio?: string;
  dimensions?: string;
  errorMessage?: string;
}

export interface ActiveStreamState {
  isStreaming: boolean;
  conversationId: string | null;
  pendingUserContent: string | null;
  pendingAssistantContent: string;
  pendingArtifact: PendingArtifactState | null;
  completedArtifact: ArtifactItem | null;
  activeProviderId: string | null;
  activeProviderName: string | null;
  activeModelId: string | null;
  activeModelName: string | null;
  autoReason: string | null;
  error: NormalizedApiError | null;
  lastUsage: TokenUsage | null;
}

const INITIAL_STREAM: ActiveStreamState = {
  isStreaming: false,
  conversationId: null,
  pendingUserContent: null,
  pendingAssistantContent: "",
  pendingArtifact: null,
  completedArtifact: null,
  activeProviderId: null,
  activeProviderName: null,
  activeModelId: null,
  activeModelName: null,
  autoReason: null,
  error: null,
  lastUsage: null,
};

export function useChatStream() {
  const [streamState, setStreamState] = useState<ActiveStreamState>(INITIAL_STREAM);
  const abortRef = useRef<AbortController | null>(null);
  const qc = useQueryClient();
  const navigate = useNavigate();

  const stopGeneration = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setStreamState((s) => ({ ...s, isStreaming: false }));
  }, []);

  const clearError = useCallback(() => {
    setStreamState((s) => ({ ...s, error: null }));
  }, []);

  const runStream = useCallback(
    async (params: {
      conversationId?: string;
      projectId?: string | null;
      providerId: string;
      modelId: string;
      prompt?: string;
      attachments?: AttachmentItem[];
      reasoningMode?: "standard" | "max" | "ultra_max";
      taskCategory?: string;
      action?: "send" | "regenerate" | "continue" | "edit";
      targetMessageId?: string;
    }) => {
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      let resolvedConvId = params.conversationId ?? null;
      let latestAssistantText = "";
      let latestArtifact: ArtifactItem | null = null;
      let latestModelMeta = {
        provider_id: params.providerId,
        model_id: params.modelId,
      };

      setStreamState({
        ...INITIAL_STREAM,
        isStreaming: true,
        conversationId: resolvedConvId,
        pendingUserContent: params.action === "send" || params.action === "edit" ? (params.prompt ?? null) : null,
        activeProviderId: params.providerId,
        activeModelId: params.modelId,
      });

      try {
        await streamChatCompletion(
          {
            conversation_id: params.conversationId ?? null,
            project_id: params.projectId ?? null,
            provider_id: params.providerId,
            model_id: params.modelId,
            prompt: params.prompt ?? null,
            attachments: params.attachments ?? null,
            reasoning_mode: params.reasoningMode ?? "standard",
            task_category: params.taskCategory ?? null,
            action: params.action ?? "send",
            target_message_id: params.targetMessageId ?? null,
          },
          {
            onMeta: (meta) => {
              resolvedConvId = meta.conversation_id;
              latestModelMeta = {
                provider_id: meta.provider_id,
                model_id: meta.model_id,
              };
              setStreamState((s) => ({
                ...s,
                conversationId: meta.conversation_id,
                activeProviderId: meta.provider_id,
                activeProviderName: meta.provider_name,
                activeModelId: meta.model_id,
                activeModelName: meta.model_name,
                autoReason: meta.auto_reason ?? null,
              }));
              if (!params.conversationId && meta.conversation_id) {
                navigate(`/chat/${meta.conversation_id}`, { replace: true });
              }
            },
            onDelta: (text) => {
              latestAssistantText += text;
              setStreamState((s) => ({
                ...s,
                pendingAssistantContent: s.pendingAssistantContent + text,
              }));
            },
            onArtifactStart: (ev) => {
              setStreamState((s) => ({
                ...s,
                pendingArtifact: {
                  project_type: ev.project_type,
                  status: ev.status ?? "planning",
                  stage: ev.stage,
                  aspect_ratio: ev.aspect_ratio,
                  dimensions: ev.dimensions,
                },
              }));
            },
            onArtifactStage: (ev) => {
              setStreamState((s) => ({
                ...s,
                pendingArtifact: s.pendingArtifact
                  ? {
                      ...s.pendingArtifact,
                      status: ev.status ?? s.pendingArtifact.status,
                      stage: ev.stage,
                    }
                  : {
                      project_type: "website",
                      status: ev.status ?? "generating",
                      stage: ev.stage,
                    },
              }));
            },
            onArtifactReady: (artifact) => {
              latestArtifact = artifact;
              setStreamState((s) => ({
                ...s,
                pendingArtifact: s.pendingArtifact
                  ? { ...s.pendingArtifact, status: "completed", stage: "Completed" }
                  : null,
                completedArtifact: artifact,
              }));
            },
            onDone: (done) => {
              const finalArtifact = done.artifact ?? latestArtifact;
              // Optimistically update the conversation cache so the completed artifact card
              // stays mounted without any flicker or disappearance while refetching.
              qc.setQueryData<ConversationDetail>(
                ["conversation", done.conversation_id],
                (prev) => {
                  if (!prev) return prev;
                  const nowIso = new Date().toISOString();
                  const nextMessages = [...prev.messages];
                  if (
                    params.action === "send" &&
                    params.prompt &&
                    !nextMessages.some((m) => m.role === "user" && m.content === params.prompt)
                  ) {
                    nextMessages.push({
                      id: `optimistic-user-${Date.now()}`,
                      conversation_id: done.conversation_id,
                      role: "user",
                      content: params.prompt,
                      model_id: null,
                      provider_id: null,
                      token_usage: null,
                      attachments: params.attachments ?? null,
                      artifact: null,
                      error_message: null,
                      created_at: nowIso,
                    });
                  }
                  const existingIdx = nextMessages.findIndex((m) => m.id === done.message_id);
                  const assistantMsg = {
                    id: done.message_id,
                    conversation_id: done.conversation_id,
                    role: "assistant" as const,
                    content:
                      latestAssistantText ||
                      (finalArtifact ? `Your **${finalArtifact.title}** is ready.` : ""),
                    model_id: done.model_id ?? latestModelMeta.model_id,
                    provider_id: done.provider_id ?? latestModelMeta.provider_id,
                    token_usage: done.usage,
                    attachments: null,
                    artifact: finalArtifact ?? null,
                    error_message: null,
                    created_at: nowIso,
                  };
                  if (existingIdx >= 0) {
                    nextMessages[existingIdx] = assistantMsg;
                  } else {
                    nextMessages.push(assistantMsg);
                  }
                  return {
                    ...prev,
                    messages: nextMessages,
                    updated_at: nowIso,
                  };
                }
              );

              setStreamState((s) => ({
                ...s,
                isStreaming: false,
                lastUsage: done.usage,
                pendingUserContent: null,
                pendingAssistantContent: "",
                pendingArtifact: null,
                completedArtifact: finalArtifact ?? null,
              }));
              qc.invalidateQueries({ queryKey: ["conversations"] });
              qc.invalidateQueries({ queryKey: ["conversation", done.conversation_id] });
              qc.invalidateQueries({ queryKey: ["preferences"] });
              qc.invalidateQueries({ queryKey: ["auth"] });
            },
            onError: (err) => {
              setStreamState((s) => ({
                ...s,
                isStreaming: false,
                pendingArtifact: s.pendingArtifact
                  ? {
                      ...s.pendingArtifact,
                      status: "failed",
                      stage: "Generation failed",
                      errorMessage: err.message,
                    }
                  : null,
                error: err,
              }));
              if (resolvedConvId) {
                qc.invalidateQueries({ queryKey: ["conversation", resolvedConvId] });
                qc.invalidateQueries({ queryKey: ["conversations"] });
              }
            },
          },
          controller.signal
        );
      } catch (err) {
        if ((err as Error).name === "AbortError") {
          if (resolvedConvId) {
            qc.invalidateQueries({ queryKey: ["conversation", resolvedConvId] });
          }
          setStreamState((s) => ({
            ...s,
            isStreaming: false,
            pendingArtifact: s.pendingArtifact
              ? {
                  ...s.pendingArtifact,
                  status: "failed",
                  stage: "Generation stopped",
                  errorMessage: "Generation was stopped before completion.",
                }
              : null,
          }));
          return;
        }
        setStreamState((s) => ({
          ...s,
          isStreaming: false,
          pendingArtifact: s.pendingArtifact
            ? {
                ...s.pendingArtifact,
                status: "failed",
                stage: "Connection interrupted",
                errorMessage: "Connection interrupted while streaming. Please try again.",
              }
            : null,
          error: {
            code: "network_error",
            message: "Connection interrupted while streaming. Please try again.",
            retryable: true,
          },
        }));
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [navigate, qc]
  );

  return { streamState, runStream, stopGeneration, clearError };
}
