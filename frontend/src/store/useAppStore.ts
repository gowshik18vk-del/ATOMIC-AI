import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { ReasoningMode } from "../types/api";

interface SelectedModelRef {
  provider_id: string;
  model_id: string;
}

interface AppState {
  sidebarCollapsed: boolean;
  mobileSidebarOpen: boolean;
  searchOpen: boolean;
  authModalOpen: boolean;
  theme: "light" | "dark" | "system";
  selectedModel: SelectedModelRef;
  activeProjectId: string | null;
  reasoningMode: ReasoningMode;

  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;
  setMobileSidebarOpen: (open: boolean) => void;
  setSearchOpen: (open: boolean) => void;
  setAuthModalOpen: (open: boolean) => void;
  setTheme: (theme: "light" | "dark" | "system") => void;
  setSelectedModel: (model: SelectedModelRef) => void;
  setActiveProjectId: (projectId: string | null) => void;
  setReasoningMode: (mode: ReasoningMode) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      mobileSidebarOpen: false,
      searchOpen: false,
      authModalOpen: false,
      theme: "system",
      selectedModel: { provider_id: "auto", model_id: "auto" },
      activeProjectId: null,
      reasoningMode: "standard",

      setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setMobileSidebarOpen: (mobileSidebarOpen) => set({ mobileSidebarOpen }),
      setSearchOpen: (searchOpen) => set({ searchOpen }),
      setAuthModalOpen: (authModalOpen) => set({ authModalOpen }),
      setTheme: (theme) => set({ theme }),
      setSelectedModel: (selectedModel) => set({ selectedModel }),
      setActiveProjectId: (activeProjectId) => set({ activeProjectId }),
      setReasoningMode: (reasoningMode) => set({ reasoningMode }),
    }),
    {
      name: "atomic-ai-ui-state",
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
        selectedModel: state.selectedModel,
        reasoningMode: state.reasoningMode,
      }),
    }
  )
);
