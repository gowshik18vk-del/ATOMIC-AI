import { useEffect, useRef, useState } from "react";
import { useLocation, useParams } from "react-router-dom";
import { ArrowDown, Download, Folder, LogIn, Trash2, User } from "lucide-react";
import {
  useClearConversation,
  useConversation,
  useUpdateConversation,
} from "../../hooks/useConversations";
import { useChatStream } from "../../hooks/useChatStream";
import { useAuthStatus, usePreferences, useProjects } from "../../hooks/useAppQueries";
import { apiClient } from "../../lib/api-client";
import { useAppStore } from "../../store/useAppStore";
import type { AttachmentItem } from "../../types/api";
import { Badge } from "../ui/Badge";
import { Composer } from "./Composer";
import { MessageList } from "./MessageList";

const STARTERS = [
  "Summarize the trade-offs between SQLite and PostgreSQL for early-stage web apps.",
  "Write a clean Python async retry decorator with exponential backoff and typing.",
  "Draft a concise architecture review checklist for a REST + SSE backend.",
  "Explain how TLS certificate pinning works in simple, accurate terms.",
];

export function ChatWorkspace() {
  const { conversationId } = useParams<{ conversationId: string }>();
  const location = useLocation();
  const initialPromptFromState = (location.state as { starterPrompt?: string } | null)?.starterPrompt;

  const {
    selectedModel,
    setSelectedModel,
    activeProjectId,
    reasoningMode,
    setAuthModalOpen,
  } = useAppStore();

  const { data: conversation } = useConversation(conversationId);
  const { data: auth } = useAuthStatus();
  const { data: prefs } = usePreferences();
  const { data: projects } = useProjects();
  const updateConversation = useUpdateConversation();
  const clearConversation = useClearConversation();
  const { streamState, runStream, stopGeneration, clearError } = useChatStream();

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const [userScrolledUp, setUserScrolledUp] = useState(false);

  // Sync default model preference on fresh chat
  useEffect(() => {
    if (!conversationId && prefs?.default_model && selectedModel.model_id === "auto") {
      if (prefs.default_model !== "auto") {
        if (auth?.auth_provider === "guest" && prefs.default_model !== "gemini-3-flash-preview") {
          return;
        }
        setSelectedModel({
          provider_id: prefs.default_provider || "auto",
          model_id: prefs.default_model,
        });
      }
    }
  }, [conversationId, prefs, auth?.auth_provider, selectedModel.model_id, setSelectedModel]);

  // Restrict guest users to Auto / Atomic AI until signed in
  useEffect(() => {
    if (
      auth?.auth_provider === "guest" &&
      selectedModel.model_id !== "auto" &&
      selectedModel.model_id !== "gemini-3-flash-preview"
    ) {
      setSelectedModel({ provider_id: "auto", model_id: "auto" });
    }
  }, [auth?.auth_provider, selectedModel.model_id, setSelectedModel]);

  // Sync conversation's saved model when opening an existing thread
  useEffect(() => {
    if (conversation) {
      setSelectedModel({
        provider_id: conversation.provider_id || "auto",
        model_id: conversation.model_id || "auto",
      });
    }
  }, [conversation?.id]);

  // Smart auto-scroll
  useEffect(() => {
    if (userScrolledUp) return;
    const el = scrollContainerRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [
    conversation?.messages.length,
    streamState.pendingAssistantContent,
    streamState.isStreaming,
    userScrolledUp,
  ]);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    setUserScrolledUp(distanceFromBottom > 80);
  };

  const scrollToBottom = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    setUserScrolledUp(false);
  };

  const handleModelChange = (next: { provider_id: string; model_id: string }) => {
    setSelectedModel(next);
    if (conversationId) {
      updateConversation.mutate({
        id: conversationId,
        payload: { provider_id: next.provider_id, model_id: next.model_id },
      });
    }
  };

  const handleSend = (prompt: string, attachments: AttachmentItem[] = []) => {
    clearError();
    setUserScrolledUp(false);
    runStream({
      conversationId,
      projectId: conversation?.project_id ?? activeProjectId,
      providerId: selectedModel.provider_id,
      modelId: selectedModel.model_id,
      prompt,
      attachments,
      reasoningMode,
      action: "send",
    });
  };

  const handleEditMessage = (messageId: string, newContent: string) => {
    if (!conversationId) return;
    clearError();
    runStream({
      conversationId,
      providerId: selectedModel.provider_id,
      modelId: selectedModel.model_id,
      prompt: newContent,
      reasoningMode,
      action: "edit",
      targetMessageId: messageId,
    });
  };

  const handleRegenerate = () => {
    if (!conversationId) return;
    clearError();
    runStream({
      conversationId,
      providerId: selectedModel.provider_id,
      modelId: selectedModel.model_id,
      reasoningMode,
      action: "regenerate",
    });
  };

  const handleRetry = () => {
    if (conversationId) {
      handleRegenerate();
    } else if (streamState.pendingUserContent) {
      handleSend(streamState.pendingUserContent);
    }
  };

  const handleContinue = () => {
    if (!conversationId) return;
    clearError();
    runStream({
      conversationId,
      providerId: selectedModel.provider_id,
      modelId: selectedModel.model_id,
      reasoningMode,
      action: "continue",
    });
  };

  const handleExport = async () => {
    if (!conversationId) return;
    const data = await apiClient.exportConversation(conversationId);
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${(data.title || "conversation").replace(/[^a-z0-9-_]/gi, "_")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const activeProject = projects?.find(
    (p) => p.id === (conversation?.project_id ?? activeProjectId)
  );
  const messages = conversation?.messages ?? [];
  const isEmpty =
    !conversationId &&
    messages.length === 0 &&
    !streamState.isStreaming &&
    !streamState.pendingUserContent &&
    !streamState.error;

  return (
    <div className="flex h-full flex-col">
      {/* Subtle Top Bar */}
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-[var(--border-subtle)] px-4 sm:px-6">
        <div className="flex min-w-0 items-center gap-2 pl-8 lg:pl-0">
          <h1 className="truncate text-sm font-medium text-[var(--text-primary)]">
            {conversation?.title ?? "New Chat"}
          </h1>
          {activeProject && (
            <Badge variant="accent">
              <Folder className="h-3 w-3" />
              {activeProject.name}
            </Badge>
          )}
        </div>

        <div className="flex items-center gap-2">
          {conversationId && (
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={handleExport}
                title="Export conversation JSON"
                aria-label="Export conversation"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                <Download className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => clearConversation.mutate(conversationId)}
                title="Clear messages"
                aria-label="Clear messages"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--danger)] cursor-pointer"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Direct Sign-In / Account Access Header Button */}
          {(!auth || auth.auth_provider === "guest" || !auth.email) ? (
            <button
              type="button"
              onClick={() => setAuthModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs font-medium text-[var(--accent)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <LogIn className="h-3.5 w-3.5" />
              <span>Sign In</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => setAuthModalOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-2.5 py-1 text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <User className="h-3.5 w-3.5" />
              <span className="max-w-[120px] truncate">{auth.name}</span>
            </button>
          )}
        </div>
      </header>

      {/* Main Message Area */}
      <div
        ref={scrollContainerRef}
        onScroll={handleScroll}
        className="relative flex-1 overflow-y-auto"
      >
        {isEmpty ? (
          <div className="mx-auto flex h-full max-w-2xl flex-col items-center justify-center px-4 py-12 text-center">
            <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-sm font-semibold tracking-tight text-[var(--accent)]">
              A
            </div>
            <h2 className="text-2xl font-medium tracking-tight text-[var(--text-primary)] sm:text-3xl">
              What can I help you with?
            </h2>
            <p className="mt-2 max-w-md text-sm text-[var(--text-secondary)]">
              Start a conversation across verified zero-cost AI models with persistent history.
            </p>
            <div className="mt-8 grid w-full gap-2.5 sm:grid-cols-2">
              {STARTERS.map((starter) => (
                <button
                  key={starter}
                  type="button"
                  onClick={() => handleSend(starter)}
                  className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5 text-left text-xs leading-5 text-[var(--text-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] transition-colors cursor-pointer"
                >
                  {starter}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <MessageList
            messages={messages}
            isStreaming={streamState.isStreaming}
            pendingUserContent={streamState.pendingUserContent}
            pendingAssistantContent={streamState.pendingAssistantContent}
            pendingArtifact={streamState.pendingArtifact}
            completedArtifact={streamState.completedArtifact}
            activeModelName={streamState.activeModelName}
            activeProviderName={streamState.activeProviderName}
            autoReason={streamState.autoReason}
            error={streamState.error}
            onEditMessage={handleEditMessage}
            onRegenerate={handleRegenerate}
            onContinue={handleContinue}
            onRetryAfterError={handleRetry}
          />
        )}

        {userScrolledUp && (
          <div className="pointer-events-none sticky bottom-3 z-10 flex justify-center">
            <button
              type="button"
              onClick={scrollToBottom}
              className="pointer-events-auto inline-flex items-center gap-1.5 rounded-full border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs font-medium text-[var(--text-primary)] shadow-md hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              <ArrowDown className="h-3.5 w-3.5" />
              Latest message
            </button>
          </div>
        )}
      </div>

      {/* Composer */}
      <Composer
        isStreaming={streamState.isStreaming}
        onSend={handleSend}
        onStop={stopGeneration}
        selectedModel={selectedModel}
        onModelChange={handleModelChange}
        initialText={initialPromptFromState ?? ""}
      />
    </div>
  );
}
