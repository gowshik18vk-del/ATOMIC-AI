import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Infinity as InfinityIcon, KeyRound, LogOut, X } from "lucide-react";
import {
  useApplyReferral,
  useAuthStatus,
  useFirebaseLogin,
} from "../../hooks/useAppQueries";
import { setStoredSessionToken } from "../../lib/api-client";
import {
  signInWithGoogleFirebase,
  signOutFirebase,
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
  const applyReferral = useApplyReferral();
  const qc = useQueryClient();

  const [accessCode, setAccessCode] = useState("");
  const [authBusy, setAuthBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  if (!authModalOpen) return null;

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

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div
        role="dialog"
        aria-label="Account & Credits"
        className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-5 shadow-xl space-y-5"
      >
        <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
          <div>
            <h2 className="text-base font-semibold text-[var(--text-primary)]">
              Account & Credits
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Sign in with Firebase Google Authentication to unlock all AI models.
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
                      Unlimited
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

        {/* Firebase Google Authentication */}
        {(!auth || auth.auth_provider === "guest" || !auth.email) && (
          <button
            type="button"
            disabled={authBusy || firebaseLogin.isPending}
            onClick={handleGoogleSignIn}
            className="flex w-full items-center justify-center gap-2.5 rounded-xl border border-[var(--border-strong)] bg-[var(--bg-primary)] px-4 py-2.5 text-sm font-medium text-[var(--text-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer disabled:opacity-60"
          >
            <GoogleIcon className="h-4 w-4" />
            <span>{authBusy ? "Connecting to Google..." : "Continue with Google"}</span>
          </button>
        )}

        {/* Access Code Redemption (ATOMIC AI = 10,000/day, ATOMIC14 = Unlimited) */}
        {auth && !auth.is_unlimited && (
          <div className="space-y-2.5 border-t border-[var(--border-subtle)] pt-4">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--text-primary)]">
              <KeyRound className="h-3.5 w-3.5 text-[var(--accent)]" />
              <span>Redeem Access Code</span>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (!accessCode.trim() || applyReferral.isPending) return;
                applyReferral.mutate(accessCode.trim(), {
                  onSuccess: (updated) => {
                    setAccessCode("");
                    if (updated.is_unlimited) {
                      setFeedback("Unlimited access unlocked!");
                    } else {
                      setFeedback("Upgraded to 10,000 credits/day!");
                    }
                  },
                  onError: (err) => setFeedback((err as Error).message),
                });
              }}
              className="flex items-center gap-2"
            >
              <input
                type="text"
                value={accessCode}
                onChange={(e) => setAccessCode(e.target.value)}
                placeholder="Enter access code..."
                className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-primary)] px-2.5 py-1.5 text-xs focus:border-[var(--accent)] focus:outline-none"
              />
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={!accessCode.trim() || applyReferral.isPending}
              >
                Apply
              </Button>
            </form>
          </div>
        )}

        {feedback && <p className="text-xs text-[var(--accent)]">{feedback}</p>}
      </div>
    </div>
  );
}
