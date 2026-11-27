import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Braces, FileText, Globe, HardDrive, Puzzle, Terminal } from "lucide-react";
import { usePlugins } from "../../hooks/useAppQueries";
import { apiClient } from "../../lib/api-client";
import { Badge } from "../ui/Badge";

const ICON_MAP: Record<string, typeof Puzzle> = {
  "file-text": FileText,
  braces: Braces,
  globe: Globe,
  terminal: Terminal,
  "hard-drive": HardDrive,
};

export function PluginsView() {
  const qc = useQueryClient();
  const { data: plugins = [], isLoading } = usePlugins();

  const togglePlugin = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      apiClient.updatePlugin(id, { enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["plugins"] }),
  });

  return (
    <div className="h-full overflow-y-auto p-6 sm:p-8">
      <div className="mx-auto max-w-4xl">
        <div className="border-b border-[var(--border-subtle)] pb-5">
          <h1 className="text-2xl font-semibold tracking-tight">Plugins & Integrations</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Manage workspace capabilities and permissions. External integrations remain clearly marked until live.
          </p>
        </div>

        {isLoading && <p className="mt-6 text-xs text-[var(--text-muted)]">Loading plugins...</p>}

        <div className="mt-6 space-y-3">
          {plugins.map((plugin) => {
            const Icon = ICON_MAP[plugin.icon] ?? Puzzle;
            const isComingSoon = plugin.connection_status === "coming_soon";

            return (
              <div
                key={plugin.id}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 sm:flex-row sm:items-center"
              >
                <div className="flex items-start gap-3.5">
                  <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--bg-secondary)] text-[var(--text-primary)]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-[var(--text-primary)]">
                        {plugin.name}
                      </h2>
                      <Badge variant="neutral">{plugin.category}</Badge>
                      {isComingSoon ? (
                        <Badge variant="warning">Coming soon</Badge>
                      ) : plugin.enabled ? (
                        <Badge variant="success">Active</Badge>
                      ) : (
                        <Badge variant="neutral">Disabled</Badge>
                      )}
                    </div>
                    <p className="mt-1 text-xs leading-5 text-[var(--text-secondary)]">
                      {plugin.description}
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {plugin.permissions.map((perm) => (
                        <span
                          key={perm}
                          className="rounded bg-[var(--bg-secondary)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]"
                        >
                          {perm}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-3 self-end sm:self-center">
                  <label className="inline-flex items-center gap-2 text-xs font-medium text-[var(--text-secondary)]">
                    <input
                      type="checkbox"
                      disabled={isComingSoon || togglePlugin.isPending}
                      checked={plugin.enabled}
                      onChange={(e) =>
                        togglePlugin.mutate({ id: plugin.id, enabled: e.target.checked })
                      }
                      aria-label={`Enable ${plugin.name}`}
                      className="h-4 w-4 accent-[var(--accent)] cursor-pointer disabled:cursor-not-allowed"
                    />
                    <span>{isComingSoon ? "Unavailable" : plugin.enabled ? "Enabled" : "Disabled"}</span>
                  </label>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
