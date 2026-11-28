import { useEffect, type ReactNode } from "react";
import { useApplyReferral, useFirebaseLogin, usePreferences } from "../../hooks/useAppQueries";
import { consumeFirebaseRedirectIdToken } from "../../lib/firebase";
import { useAppStore } from "../../store/useAppStore";
import { AuthModal } from "../auth/AuthModal";
import { SearchDialog } from "../search/SearchDialog";
import { Sidebar } from "./Sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  const { theme, setTheme, setSearchOpen } = useAppStore();
  const { data: prefs } = usePreferences();
  const applyReferral = useApplyReferral();
  const firebaseLogin = useFirebaseLogin();

  useEffect(() => {
    consumeFirebaseRedirectIdToken()
      .then((idToken) => {
        if (idToken) {
          firebaseLogin.mutate(idToken);
        }
      })
      .catch(() => {
        // ignore redirect errors outside explicit sign-in flow
      });
  }, []);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const refCode = params.get("ref");
    if (refCode && refCode.trim()) {
      applyReferral.mutate(refCode.trim(), {
        onSettled: () => {
          params.delete("ref");
          const qs = params.toString();
          const cleanUrl = `${window.location.pathname}${qs ? `?${qs}` : ""}${window.location.hash}`;
          window.history.replaceState({}, "", cleanUrl);
        },
      });
    }
  }, []);

  useEffect(() => {
    if (prefs?.theme) {
      setTheme(prefs.theme);
    }
  }, [prefs?.theme, setTheme]);

  useEffect(() => {
    const root = document.documentElement;
    const apply = (mode: "light" | "dark" | "system") => {
      const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const isDark = mode === "dark" || (mode === "system" && prefersDark);
      root.classList.toggle("dark", isDark);
    };
    apply(theme);
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => {
      if (theme === "system") apply("system");
    };
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, [theme]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(true);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [setSearchOpen]);

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[var(--bg-primary)] text-[var(--text-primary)]">
      <Sidebar />
      <main className="min-w-0 flex-1 overflow-hidden">{children}</main>
      <SearchDialog />
      <AuthModal />
    </div>
  );
}
