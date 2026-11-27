import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Gift, Infinity as InfinityIcon, LogIn, LogOut, Mail, ShieldCheck, X } from "lucide-react";
import {
  useApplyReferral,
  useAuthStatus,
  useDirectLogin,
  useGoogleLogin,
  useOwnerLogin,
} from "../../hooks/useAppQueries";
import { setStoredSessionToken } from "../../lib/api-client";
import { useAppStore } from "../../store/useAppStore";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (cfg: {
            client_id: string;
            callback: (res: { credential: string }) => void;
          }) => void;
          renderButton: (el: HTMLElement, opts: Record<string, unknown>) => void;
        };
      };
    };
  }
}

export function AuthModal() {
  const { authModalOpen, setAuthModalOpen } = useAppStore();
  const { data: auth } = useAuthStatus();
  const googleLogin = useGoogleLogin();
  const ownerLogin = useOwnerLogin();
  const applyReferral = useApplyReferral();
  const directLogin = useDirectLogin();
  const qc = useQueryClient();

  const [emailInput, setEmailInput] = useState("");
  const [nameInput, setNameInput] = useState("");
  const [referralInput, setReferralInput] = useState("");
  const [ownerToken, setOwnerToken] = useState("");
  const [showOwnerForm, setShowOwnerForm] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const googleBtnRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!authModalOpen || !auth?.google_login_enabled || !auth.google_client_id) return;

    const renderBtn = () => {
      if (!window.google?.accounts?.id || !googleBtnRef.current) return;
      googleBtnRef.current.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: auth.google_client_id!,
        callback: (res) => {
          googleLogin.mutate(res.credential, {
            onSuccess: () => setFeedback("Signed in with Google."),
            onError: (err) => setFeedback((err as Error).message),
          });
        },
      });
      window.google.accounts.id.renderButton(googleBtnRef.current, {
        theme: "outline",
        size: "large",
        width: 320,
      });
    };

    if (window.google?.accounts?.id) {
      renderBtn();
      return;
    }

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = renderBtn;
    document.head.appendChild(script);
  }, [authModalOpen, auth?.google_login_enabled, auth?.google_client_id, googleLogin]);

  if (!authModalOpen) return null;

  const referralLink = auth
    ? `${window.location.origin}/?ref=${encodeURIComponent(auth.referral_code)}`
    : "";

  const handleCopyReferral = async () => {
    if (!referralLink) return;
    await navigator.clipboard.writeText(referralLink);
    setCopiedLink(true);
    setTimeout(() => setCopiedLink(false), 1800);
  };

  const handleSignOut = () => {
    setStoredSessionToken(null);
    qc.invalidateQueries({ queryKey: ["auth"] });
    setFeedback("Signed out to guest workspace.");
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div
        role="dialog"
        aria-label="Account, Credits & Referrals"
        className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 shadow-xl space-y-5"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Account, Credits & Referrals
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Sign in with Google or share your referral link for 10,000 daily credits.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setAuthModalOpen(false)}
            aria-label="Close account modal"
            className="rounded-lg p-1 text-[var(--text-muted)] hover:bg-[var(--bg-hover)] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Account & Credit Summary */}
        {auth && (
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-3.5 space-y-2">
            <div className="flex items-center justify-between">
              <div>
                <div className="flex items-center gap-2 text-sm font-medium">
                  <span>{auth.name}</span>
                  {auth.is_unlimited ? (
                    <Badge variant="accent">
                      <InfinityIcon className="h-3 w-3" />
                      Owner Unlimited
                    </Badge>
                  ) : auth.daily_credit_limit >= 10000 ? (
                    <Badge variant="success">10,000 / day</Badge>
                  ) : (
                    <Badge variant="neutral">5,000 / day</Badge>
                  )}
                </div>
                {auth.email && (
                  <div className="text-xs text-[var(--text-muted)]">{auth.email}</div>
                )}
              </div>
              {auth.auth_provider !== "guest" && (
                <Button variant="ghost" size="sm" onClick={handleSignOut}>
                  <LogOut className="h-3.5 w-3.5" />
                  Sign out
                </Button>
              )}
            </div>

            {!auth.is_unlimited && (
              <div className="text-xs text-[var(--text-secondary)]">
                Remaining today:{" "}
                <strong className="text-[var(--text-primary)]">
                  {(auth.credits_remaining_today ?? 0).toLocaleString()}
                </strong>{" "}
                / {auth.daily_credit_limit.toLocaleString()} credits
              </div>
            )}
          </div>
        )}

        {/* Direct Email Sign-In / Register */}
        {(!auth || auth.auth_provider === "guest" || !auth.email) && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!emailInput.trim() || directLogin.isPending) return;
              directLogin.mutate(
                { email: emailInput.trim(), name: nameInput.trim() || undefined },
                {
                  onSuccess: () => {
                    setFeedback("Signed in successfully!");
                    setEmailInput("");
                    setNameInput("");
                  },
                  onError: (err) => setFeedback((err as Error).message),
                }
              );
            }}
            className="space-y-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-3.5"
          >
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
              <Mail className="h-4 w-4 text-[var(--accent)]" />
              <span>Direct Sign-In or Register</span>
            </div>
            <div className="space-y-2">
              <input
                type="email"
                required
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
                placeholder="Enter your email (e.g. user@example.com)"
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
              <input
                type="text"
                value={nameInput}
                onChange={(e) => setNameInput(e.target.value)}
                placeholder="Your name (optional)"
                className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
              />
            </div>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={!emailInput.trim() || directLogin.isPending}
              className="w-full justify-center"
            >
              <LogIn className="h-3.5 w-3.5" />
              <span>{directLogin.isPending ? "Signing in..." : "Continue with Email"}</span>
            </Button>
          </form>
        )}

        {/* Google Login */}
        <div className="space-y-2">
          <div className="text-xs font-medium text-[var(--text-secondary)]">
            Google Account Sign-In
          </div>
          {auth?.google_login_enabled ? (
            <div ref={googleBtnRef} className="min-h-[40px]" />
          ) : (
            <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-secondary)] p-3 text-xs text-[var(--text-secondary)]">
              Google OAuth Client ID is not configured yet (`GOOGLE_CLIENT_ID`). Set it in `.env`
              to enable one-click Google login for all users, or sign in as Owner below.
            </div>
          )}
        </div>

        {/* Referral Sharing & Redemption */}
        {auth && (
          <div className="space-y-3 border-t border-[var(--border-subtle)] pt-4">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
              <Gift className="h-4 w-4 text-[var(--accent)]" />
              <span>Share Referral Link (Friends Get 10,000 Credits/Day)</span>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={referralLink}
                className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-2.5 py-1.5 font-mono text-[11px] text-[var(--text-secondary)]"
              />
              <Button variant="secondary" size="sm" onClick={handleCopyReferral}>
                {copiedLink ? (
                  <Check className="h-3.5 w-3.5 text-[var(--success)]" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
                <span>{copiedLink ? "Copied" : "Copy"}</span>
              </Button>
            </div>
            <div className="text-[11px] text-[var(--text-muted)]">
              Code: <span className="font-mono font-semibold text-[var(--text-primary)]">{auth.referral_code}</span>
            </div>

            {!auth.is_unlimited && !auth.referred_by_code && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!referralInput.trim() || applyReferral.isPending) return;
                  applyReferral.mutate(referralInput.trim(), {
                    onSuccess: () => {
                      setReferralInput("");
                      setFeedback("Referral applied! Upgraded to 10,000 credits/day.");
                    },
                    onError: (err) => setFeedback((err as Error).message),
                  });
                }}
                className="flex items-center gap-2 pt-1"
              >
                <input
                  type="text"
                  value={referralInput}
                  onChange={(e) => setReferralInput(e.target.value)}
                  placeholder="Enter friend referral code (e.g. ATOMIC-10K)"
                  className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-2.5 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={!referralInput.trim() || applyReferral.isPending}
                >
                  Apply
                </Button>
              </form>
            )}
          </div>
        )}

        {/* Owner Unlimited Access */}
        {!auth?.is_owner && (
          <div className="border-t border-[var(--border-subtle)] pt-3">
            {!showOwnerForm ? (
              <button
                type="button"
                onClick={() => setShowOwnerForm(true)}
                className="inline-flex items-center gap-1.5 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
              >
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>Owner Sign-In (Unlimited Usage)</span>
              </button>
            ) : (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (!ownerToken.trim() || ownerLogin.isPending) return;
                  ownerLogin.mutate(
                    { token: ownerToken.trim() },
                    {
                      onSuccess: () => {
                        setOwnerToken("");
                        setShowOwnerForm(false);
                        setFeedback("Signed in as Owner with Unlimited Usage.");
                      },
                      onError: (err) => setFeedback((err as Error).message),
                    }
                  );
                }}
                className="space-y-2"
              >
                <input
                  type="password"
                  value={ownerToken}
                  onChange={(e) => setOwnerToken(e.target.value)}
                  placeholder="Enter OWNER_ADMIN_TOKEN..."
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-3 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
                />
                <div className="flex justify-end gap-2">
                  <Button variant="ghost" size="sm" type="button" onClick={() => setShowOwnerForm(false)}>
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    disabled={!ownerToken.trim() || ownerLogin.isPending}
                  >
                    Unlock Unlimited
                  </Button>
                </div>
              </form>
            )}
          </div>
        )}

        {feedback && (
          <p className="text-xs text-[var(--accent)]">{feedback}</p>
        )}
      </div>
    </div>
  );
}
