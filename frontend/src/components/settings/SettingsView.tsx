import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Download, KeyRound, Monitor, Moon, Sun, Trash2 } from "lucide-react";
import { useConversations, useDeleteConversation } from "../../hooks/useConversations";
import { useModels } from "../../hooks/useModels";
import { useApplyReferral, useAuthStatus, usePreferences, useUpdatePreferences } from "../../hooks/useAppQueries";
import { apiClient } from "../../lib/api-client";
import { useAppStore } from "../../store/useAppStore";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

export function SettingsView() {
  const qc = useQueryClient();
  const { data: prefs } = usePreferences();
  const { data: auth } = useAuthStatus();
  const { data: catalogue } = useModels();
  const { data: conversations = [] } = useConversations();
  const updatePrefs = useUpdatePreferences();
  const applyReferral = useApplyReferral();
  const deleteConversation = useDeleteConversation();
  const { setTheme } = useAppStore();
  const isGuest = false;

  const [tab, setTab] = useState<"general" | "appearance" | "models" | "data">("general");
  const [instructions, setInstructions] = useState<string | null>(null);
  const [accessCode, setAccessCode] = useState("");
  const [codeFeedback, setCodeFeedback] = useState<{ ok: boolean; msg: string } | null>(null);

  const effectiveInstructions = instructions ?? prefs?.custom_instructions ?? "";

  const handleExportAll = async () => {
    const detailed = await Promise.all(
      conversations.map((c) => apiClient.exportConversation(c.id))
    );
    const blob = new Blob([JSON.stringify(detailed, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "atomic-ai-conversations.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleClearAll = async () => {
    if (!window.confirm("Delete all conversations from this workspace?")) return;
    await Promise.all(conversations.map((c) => deleteConversation.mutateAsync(c.id)));
    qc.invalidateQueries({ queryKey: ["conversations"] });
  };

  return (
    <div className="h-full overflow-y-auto p-6 sm:p-8">
      <div className="mx-auto max-w-3xl">
        <div className="border-b border-[var(--border-subtle)] pb-5">
          <h1 className="text-2xl font-semibold tracking-tight">Settings & Customization</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Customize response behavior, appearance, default free model, and conversation data.
          </p>
        </div>

        {/* Tabs */}
        <div className="mt-5 flex flex-wrap gap-1.5 border-b border-[var(--border-subtle)] pb-3">
          {(
            [
              ["general", "General & Instructions"],
              ["appearance", "Appearance"],
              ["models", "Models"],
              ["data", "Data & Privacy"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium cursor-pointer transition-colors ${
                tab === id
                  ? "bg-[var(--accent-soft)] text-[var(--accent-text)]"
                  : "text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "general" && (
          <div className="mt-6 space-y-5">
            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 space-y-4">
              <div>
                <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                  Custom Instructions
                </label>
                <textarea
                  rows={4}
                  value={effectiveInstructions}
                  onChange={(e) => setInstructions(e.target.value)}
                  placeholder="Tell ATOMIC AI how you prefer answers to be structured, your background, or coding standards..."
                  className="w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-3 text-sm focus:border-[var(--accent)] focus:outline-none"
                />
                <div className="mt-2 flex justify-end">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() =>
                      updatePrefs.mutate({ custom_instructions: effectiveInstructions })
                    }
                  >
                    Save Instructions
                  </Button>
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                    Preferred Response Length
                  </label>
                  <select
                    value={prefs?.response_length ?? "balanced"}
                    onChange={(e) =>
                      updatePrefs.mutate({
                        response_length: e.target.value as "concise" | "balanced" | "detailed",
                      })
                    }
                    className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm"
                  >
                    <option value="concise">Concise</option>
                    <option value="balanced">Balanced</option>
                    <option value="detailed">Detailed</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-[var(--text-secondary)]">
                    Preferred Response Tone
                  </label>
                  <select
                    value={prefs?.response_tone ?? "professional"}
                    onChange={(e) =>
                      updatePrefs.mutate({
                        response_tone: e.target.value as
                          | "professional"
                          | "neutral"
                          | "friendly"
                          | "technical",
                      })
                    }
                    className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm"
                  >
                    <option value="professional">Professional</option>
                    <option value="neutral">Neutral</option>
                    <option value="friendly">Friendly</option>
                    <option value="technical">Technical</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-[var(--accent)]" />
                  <h2 className="text-sm font-semibold">Admin & Unlimited Credits</h2>
                </div>
                {auth?.is_unlimited ? (
                  <Badge variant="success">Admin · Unlimited Credits Active</Badge>
                ) : (
                  <Badge variant="neutral">
                    {(auth?.credits_remaining_today ?? 5000).toLocaleString()} / {(auth?.daily_credit_limit ?? 5000).toLocaleString()} cr
                  </Badge>
                )}
              </div>
              <p className="text-xs text-[var(--text-secondary)]">
                Enter your Admin access code to unlock unlimited daily credits for image, video, and AI models.
              </p>
              <div className="flex flex-wrap gap-2">
                <input
                  type="text"
                  value={accessCode}
                  onChange={(e) => setAccessCode(e.target.value)}
                  placeholder="Enter admin code (e.g. atomic141112)"
                  className="flex-1 min-w-[200px] rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm focus:border-[var(--accent)] focus:outline-none"
                />
                <Button
                  variant="primary"
                  size="sm"
                  disabled={!accessCode.trim() || applyReferral.isPending}
                  onClick={() => {
                    setCodeFeedback(null);
                    applyReferral.mutate(accessCode.trim(), {
                      onSuccess: (updated) => {
                        setCodeFeedback({
                          ok: true,
                          msg: updated.is_unlimited
                            ? "Unlimited Admin Credits activated!"
                            : `Credit limit upgraded to ${updated.daily_credit_limit.toLocaleString()}/day.`,
                        });
                        setAccessCode("");
                      },
                      onError: (err) => {
                        setCodeFeedback({
                          ok: false,
                          msg: err instanceof Error ? err.message : "Invalid access code.",
                        });
                      },
                    });
                  }}
                >
                  {applyReferral.isPending ? "Activating..." : "Activate Code"}
                </Button>
              </div>
              {codeFeedback && (
                <p className={`text-xs ${codeFeedback.ok ? "text-emerald-500" : "text-[var(--danger)]"}`}>
                  {codeFeedback.msg}
                </p>
              )}
            </div>
          </div>
        )}

        {tab === "appearance" && (
          <div className="mt-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5">
            <h2 className="text-sm font-semibold">Theme</h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Choose between Warm White light mode, Graphite & Charcoal dark mode, or System sync.
            </p>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              {(
                [
                  ["light", "Warm White", Sun],
                  ["dark", "Graphite Dark", Moon],
                  ["system", "System", Monitor],
                ] as const
              ).map(([id, label, Icon]) => {
                const active = (prefs?.theme ?? "system") === id;
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => {
                      setTheme(id);
                      updatePrefs.mutate({ theme: id });
                    }}
                    className={`flex items-center gap-2.5 rounded-xl border p-3.5 text-sm font-medium cursor-pointer ${
                      active
                        ? "border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent-text)]"
                        : "border-[var(--border-subtle)] bg-[var(--bg-primary)] hover:bg-[var(--bg-hover)]"
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {tab === "models" && (
          <div className="mt-6 space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5">
            <div>
              <h2 className="text-sm font-semibold">Default Free Model</h2>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Only verified zero-cost models are eligible. Auto mode dynamically selects the best available free model.
              </p>
            </div>
            <select
              value={`${prefs?.default_provider ?? "auto"}::${prefs?.default_model ?? "auto"}`}
              onChange={(e) => {
                const [default_provider, default_model] = e.target.value.split("::");
                updatePrefs.mutate({ default_provider, default_model });
              }}
              className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm"
            >
              <option value="auto::auto">Auto (Free)</option>
              {(catalogue?.models ?? []).map((m) => {
                const isAtomic =
                  m.model_name.trim().toLowerCase() === "atomic ai" ||
                  m.model_id.toLowerCase() === "gemini-3-flash-preview";
                const locked = isGuest && !isAtomic;
                return (
                  <option
                    key={`${m.provider_id}::${m.model_id}`}
                    value={`${m.provider_id}::${m.model_id}`}
                    disabled={locked}
                  >
                    {m.model_name} {locked ? "(Sign in to unlock)" : "(Free)"}
                  </option>
                );
              })}
            </select>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
              <Badge variant="success">
                {catalogue?.total_free_models ?? 0} verified working free models available
              </Badge>
            </div>
          </div>
        )}

        {tab === "data" && (
          <div className="mt-6 space-y-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold">Export Conversations</h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Download all saved chats and message metadata as JSON.
                </p>
              </div>
              <Button variant="secondary" onClick={handleExportAll}>
                <Download className="h-4 w-4" />
                Export All ({conversations.length})
              </Button>
            </div>

            <div className="border-t border-[var(--border-subtle)] pt-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-[var(--danger)]">Clear History</h2>
                <p className="text-xs text-[var(--text-secondary)]">
                  Permanently remove all conversations from the local workspace database.
                </p>
              </div>
              <Button variant="danger" onClick={handleClearAll} disabled={conversations.length === 0}>
                <Trash2 className="h-4 w-4" />
                Delete All Chats
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
