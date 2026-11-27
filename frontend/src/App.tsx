import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { OwnerProvidersView } from "./components/admin/OwnerProvidersView";
import { ChatWorkspace } from "./components/chat/ChatWorkspace";
import { ExploreView } from "./components/explore/ExploreView";
import { AppShell } from "./components/layout/AppShell";
import { PluginsView } from "./components/plugins/PluginsView";
import { ProjectsView } from "./components/projects/ProjectsView";
import { SettingsView } from "./components/settings/SettingsView";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppShell>
          <Routes>
            <Route path="/" element={<ChatWorkspace />} />
            <Route path="/chat/:conversationId" element={<ChatWorkspace />} />
            <Route path="/projects" element={<ProjectsView />} />
            <Route path="/explore" element={<ExploreView />} />
            <Route path="/plugins" element={<PluginsView />} />
            <Route path="/settings" element={<SettingsView />} />
            <Route path="/owner/providers" element={<OwnerProvidersView />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </AppShell>
      </BrowserRouter>
    </QueryClientProvider>
  );
}

export default App;
