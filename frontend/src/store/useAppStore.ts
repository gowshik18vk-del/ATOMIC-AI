import { create } from "zustand";
import { persist } from "zustand/middleware";

interface SelectedModelRef {
  provider_id: string;
  model_id: string;
}

interface AppState {
  sidebarCollapsed: boolean;
  mobileSidebarOpen: boolean;
  searchOpen: boolean;
  theme: "light" | "dark" | "system";
  selectedModel: SelectedModelRef;
  activeProjectId: string | null;
  temperature: number;
  maxTokens: number | null;
  jsonMode: boolean;

  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;
  setMobileSidebarOpen: (open: boolean) => void;
  setSearchOpen: (open: boolean) => void;
  setTheme: (theme: "light" | "dark" | "system") => void;
  setSelectedModel: (model: SelectedModelRef) => void;
  setActiveProjectId: (projectId: string | null) => void;
  setTemperature: (temp: number) => void;
  setMaxTokens: (tokens: number | null) => void;
  setJsonMode: (enabled: boolean) => void;
}

export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      mobileSidebarOpen: false,
      searchOpen: false,
      theme: "system",
      selectedModel: { provider_id: "auto", model_id: "auto" },
      activeProjectId: null,
      temperature: 0.7,
      maxTokens: null,
      jsonMode: false,

      setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setMobileSidebarOpen: (mobileSidebarOpen) => set({ mobileSidebarOpen }),
      setSearchOpen: (searchOpen) => set({ searchOpen }),
      setTheme: (theme) => set({ theme }),
      setSelectedModel: (selectedModel) => set({ selectedModel }),
      setActiveProjectId: (activeProjectId) => set({ activeProjectId }),
      setTemperature: (temperature) => set({ temperature }),
      setMaxTokens: (maxTokens) => set({ maxTokens }),
      setJsonMode: (jsonMode) => set({ jsonMode }),
    }),
    {
      name: "atomic-ai-ui-state",
      partialize: (state) => ({
        sidebarCollapsed: state.sidebarCollapsed,
        theme: state.theme,
        selectedModel: state.selectedModel,
        temperature: state.temperature,
      }),
    }
  )
);
