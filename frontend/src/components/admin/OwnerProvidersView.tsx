import { useState } from "react";
import { RefreshCw, ShieldCheck } from "lucide-react";
import { apiClient } from "../../lib/api-client";
import type { OwnerProvidersResponse } from "../../types/api";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

export function OwnerProvidersView() {
  const [token, setToken] = useState("");
  const [data, setData] = useState<OwnerProvidersResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadStatuses = async (refresh = false) => {
    if (!token.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.getOwnerProviders(token.trim(), refresh);
      setData(res);
    } catch (err) {
      setError((err as Error).message || "Owner authorization failed.");
      setData(null);
    } finally {
      setLoading(false);
    }
  };

  const handleValidate = async (providerId: string) => {
    if (!token.trim()) return;
    setLoading(true);
    try {
      await apiClient.validateOwnerProvider(token.trim(), providerId);
      await loadStatuses(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6 sm:p-8">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="border-b border-[var(--border-subtle)] pb-5">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-[var(--accent)]" />
            <h1 className="text-2xl font-semibold tracking-tight">
              Owner Provider Gateway Management
            </h1>
          </div>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Owner-authenticated diagnostic view. Server-side environment credentials are never exposed.
          </p>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (token.trim() && !loading) {
              loadStatuses(false);
            }
          }}
          className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4"
        >
          <input
            type="password"
            value={token}
            onChange={(e) => setToken(e.target.value)}
            placeholder="Enter OWNER_ADMIN_TOKEN..."
            className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-2 text-sm focus:border-[var(--accent)] focus:outline-none"
          />
          <Button type="submit" variant="primary" disabled={!token.trim() || loading}>
            Authenticate
          </Button>
          {data && (
            <Button type="button" variant="secondary" disabled={loading} onClick={() => loadStatuses(true)}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh Catalogue
            </Button>
          )}
        </form>

        {error && (
          <div className="rounded-xl border border-[var(--danger)]/30 bg-red-500/5 p-3.5 text-xs text-[var(--danger)]">
            {error}
          </div>
        )}

        {data && (
          <>
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
                <div className="text-[11px] text-[var(--text-muted)]">Daily Requests</div>
                <div className="mt-1 font-mono text-sm font-semibold">
                  {data.quotas.daily_requests} / {data.quotas.daily_request_limit}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
                <div className="text-[11px] text-[var(--text-muted)]">Monthly Requests</div>
                <div className="mt-1 font-mono text-sm font-semibold">
                  {data.quotas.monthly_requests} / {data.quotas.monthly_request_limit}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
                <div className="text-[11px] text-[var(--text-muted)]">Daily Tokens</div>
                <div className="mt-1 font-mono text-sm font-semibold">
                  {data.quotas.daily_tokens} / {data.quotas.daily_token_limit}
                </div>
              </div>
              <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3.5">
                <div className="text-[11px] text-[var(--text-muted)]">Monthly Tokens</div>
                <div className="mt-1 font-mono text-sm font-semibold">
                  {data.quotas.monthly_tokens} / {data.quotas.monthly_token_limit}
                </div>
              </div>
            </div>

            <div className="space-y-3">
              {data.providers.map((p) => (
                <div
                  key={p.provider_id}
                  className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold">{p.provider_name}</span>
                      <Badge
                        variant={
                          p.connection_status === "connected"
                            ? "success"
                            : p.connection_status === "error"
                              ? "danger"
                              : "neutral"
                        }
                      >
                        {p.connection_status}
                      </Badge>
                      <Badge variant={p.credential_configured ? "accent" : "neutral"}>
                        {p.credential_configured ? "Env Key Set" : "No Key"}
                      </Badge>
                    </div>
                    <Button
                      size="sm"
                      variant="secondary"
                      disabled={loading || !p.credential_configured}
                      onClick={() => handleValidate(p.provider_id)}
                    >
                      Test Connection
                    </Button>
                  </div>

                  <div className="mt-2.5 flex flex-wrap gap-4 text-xs text-[var(--text-secondary)]">
                    <span>Discovered: {p.discovered_models_count}</span>
                    <span>Verified Free: {p.verified_free_models_count}</span>
                    <span>
                      Last Check:{" "}
                      {p.last_health_check
                        ? new Date(p.last_health_check).toLocaleString()
                        : "Never"}
                    </span>
                    <span>
                      Last Refresh:{" "}
                      {p.last_catalogue_refresh
                        ? new Date(p.last_catalogue_refresh).toLocaleString()
                        : "Never"}
                    </span>
                  </div>
                  {p.data_policy_note && (
                    <p className="mt-2 text-[11px] text-[var(--text-muted)]">{p.data_policy_note}</p>
                  )}
                  {p.last_error && (
                    <p className="mt-1.5 text-xs text-[var(--danger)]">Error: {p.last_error}</p>
                  )}
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
