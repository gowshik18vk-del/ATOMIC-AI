import { useEffect, type ReactNode } from "react";
import { usePreferences } from "../../hooks/useAppQueries";
import { useAppStore } from "../../store/useAppStore";
import { SearchDialog } from "../search/SearchDialog";
import { Sidebar } from "./Sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  const { theme, setTheme, setSearchOpen } = useAppStore();
  const { data: prefs } = usePreferences();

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
    </div>
  );
}
