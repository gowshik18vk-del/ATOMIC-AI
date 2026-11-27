import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../lib/api-client";
import type { UserPreferences } from "../types/api";

export function usePreferences() {
  return useQuery({
    queryKey: ["preferences"],
    queryFn: apiClient.getPreferences,
    staleTime: 60_000,
  });
}

export function useUpdatePreferences() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: Partial<UserPreferences>) => apiClient.updatePreferences(payload),
    onSuccess: (data) => {
      qc.setQueryData(["preferences"], data);
    },
  });
}

export function useProjects() {
  return useQuery({
    queryKey: ["projects"],
    queryFn: apiClient.listProjects,
  });
}

export function usePlugins() {
  return useQuery({
    queryKey: ["plugins"],
    queryFn: apiClient.listPlugins,
  });
}
