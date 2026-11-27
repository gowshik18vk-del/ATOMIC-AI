import { useCallback, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { streamChatCompletion } from "../lib/api-client";
import type { AttachmentItem, NormalizedApiError, TokenUsage } from "../types/api";

export interface ActiveStreamState {
  isStreaming: boolean;
  conversationId: string | null;
  pendingUserContent: string | null;
  pendingAssistantContent: string;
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
      temperature?: number;
      maxTokens?: number | null;
      jsonMode?: boolean;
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
            temperature: params.temperature,
            max_tokens: params.maxTokens ?? null,
            response_format_json: params.jsonMode ?? false,
            task_category: params.taskCategory ?? null,
            action: params.action ?? "send",
            target_message_id: params.targetMessageId ?? null,
          },
          {
            onMeta: (meta) => {
              resolvedConvId = meta.conversation_id;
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
              setStreamState((s) => ({
                ...s,
                pendingAssistantContent: s.pendingAssistantContent + text,
              }));
            },
            onDone: (done) => {
              setStreamState((s) => ({
                ...s,
                isStreaming: false,
                lastUsage: done.usage,
                pendingUserContent: null,
                pendingAssistantContent: "",
              }));
              qc.invalidateQueries({ queryKey: ["conversations"] });
              qc.invalidateQueries({ queryKey: ["conversation", done.conversation_id] });
              qc.invalidateQueries({ queryKey: ["preferences"] });
            },
            onError: (err) => {
              setStreamState((s) => ({
                ...s,
                isStreaming: false,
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
          setStreamState((s) => ({ ...s, isStreaming: false }));
          return;
        }
        setStreamState((s) => ({
          ...s,
          isStreaming: false,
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
