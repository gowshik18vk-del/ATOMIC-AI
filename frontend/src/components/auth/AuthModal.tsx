import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Check, Copy, Gift, Infinity as InfinityIcon, LogIn, LogOut, Mail, ShieldCheck, X } from "lucide-react";
import {
  useApplyReferral,
  useAuthStatus,
  useFirebaseLogin,
  useOwnerLogin,
} from "../../hooks/useAppQueries";
import { setStoredSessionToken } from "../../lib/api-client";
import {
  signInWithEmailFirebase,
  signInWithGoogleFirebase,
  signOutFirebase,
  signUpWithEmailFirebase,
} from "../../lib/firebase";
import { useAppStore } from "../../store/useAppStore";
import { Badge } from "../ui/Badge";
import { Button } from "../ui/Button";

function GoogleIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
      />
    </svg>
  );
}

export function AuthModal() {
  const { authModalOpen, setAuthModalOpen } = useAppStore();
  const { data: auth } = useAuthStatus();
  const firebaseLogin = useFirebaseLogin();
  const ownerLogin = useOwnerLogin();
  const applyReferral = useApplyReferral();
  const qc = useQueryClient();

  const [authMode, setAuthMode] = useState<"signin" | "signup">("signin");
  const [emailInput, setEmailInput] = useState("");
  const [passwordInput, setPasswordInput] = useState("");
  const [nameInput, setNameInput] = useState("");
  const [referralInput, setReferralInput] = useState("");
  const [ownerToken, setOwnerToken] = useState("");
  const [showOwnerForm, setShowOwnerForm] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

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

  const handleSignOut = async () => {
    await signOutFirebase();
    setStoredSessionToken(null);
    qc.invalidateQueries({ queryKey: ["auth"] });
    setFeedback("Signed out to guest workspace.");
  };

  const handleGoogleSignIn = async () => {
    setFeedback(null);
    setAuthBusy(true);
    try {
      const idToken = await signInWithGoogleFirebase();
      if (!idToken) return; // Redirect flow initiated
      await firebaseLogin.mutateAsync(idToken);
      setFeedback("Signed in with Google.");
    } catch (err) {
      setFeedback((err as Error).message || "Google sign-in failed.");
    } finally {
      setAuthBusy(false);
    }
  };

  const handleEmailAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!emailInput.trim() || !passwordInput || authBusy) return;
    setFeedback(null);
    setAuthBusy(true);
    try {
      const idToken =
        authMode === "signup"
          ? await signUpWithEmailFirebase(emailInput.trim(), passwordInput, nameInput)
          : await signInWithEmailFirebase(emailInput.trim(), passwordInput);
      await firebaseLogin.mutateAsync(idToken);
      setEmailInput("");
      setPasswordInput("");
      setNameInput("");
      setFeedback(authMode === "signup" ? "Account created and signed in!" : "Signed in successfully!");
    } catch (err) {
      setFeedback((err as Error).message || "Authentication failed.");
    } finally {
      setAuthBusy(false);
    }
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

        {/* Firebase Authentication Methods (Only show if not signed in) */}
        {(!auth || auth.auth_provider === "guest" || !auth.email) && (
          <div className="space-y-4">
            {/* Firebase Google Sign-In (Primary) */}
            <button
              type="button"
              disabled={authBusy || firebaseLogin.isPending}
              onClick={handleGoogleSignIn}
              className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-primary)] px-4 py-2.5 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer disabled:opacity-60"
            >
              <GoogleIcon className="h-4 w-4" />
              <span>{authBusy ? "Connecting to Google..." : "Continue with Google"}</span>
            </button>

            {/* Divider */}
            <div className="relative flex items-center justify-center">
              <div className="w-full border-t border-[var(--border-subtle)]" />
              <span className="absolute bg-[var(--bg-elevated)] px-2 text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                or
              </span>
            </div>

            {/* Firebase Email & Password Sign-In / Sign-Up */}
            <form
              onSubmit={handleEmailAuth}
              className="space-y-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-primary)] p-3.5"
            >
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
                  <Mail className="h-4 w-4 text-[var(--accent)]" />
                  <span>{authMode === "signup" ? "Create Account" : "Sign In with Email"}</span>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setAuthMode((m) => (m === "signin" ? "signup" : "signin"));
                    setFeedback(null);
                  }}
                  className="text-[11px] font-medium text-[var(--accent)] hover:underline cursor-pointer"
                >
                  {authMode === "signin" ? "Need an account? Sign up" : "Have an account? Sign in"}
                </button>
              </div>
              <div className="space-y-2">
                {authMode === "signup" && (
                  <input
                    type="text"
                    value={nameInput}
                    onChange={(e) => setNameInput(e.target.value)}
                    placeholder="Your name (optional)"
                    className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
                  />
                )}
                <input
                  type="email"
                  required
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  placeholder="Email address"
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
                />
                <input
                  type="password"
                  required
                  minLength={6}
                  value={passwordInput}
                  onChange={(e) => setPasswordInput(e.target.value)}
                  placeholder="Password (min 6 characters)"
                  className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 text-xs text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:border-[var(--accent)] focus:outline-none"
                />
              </div>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={!emailInput.trim() || passwordInput.length < 6 || authBusy || firebaseLogin.isPending}
                className="w-full justify-center"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span>
                  {authBusy || firebaseLogin.isPending
                    ? "Signing in..."
                    : authMode === "signup"
                      ? "Create Account"
                      : "Sign In"}
                </span>
              </Button>
            </form>
          </div>
        )}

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
