import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient, setStoredSessionToken } from "../lib/api-client";
import type { UserPreferences } from "../types/api";

export function useAuthStatus() {
  return useQuery({
    queryKey: ["auth"],
    queryFn: apiClient.getMe,
    staleTime: 30_000,
  });
}

export function useDirectLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { email: string; name?: string; password?: string }) =>
      apiClient.loginDirect(payload),
    onSuccess: (res) => {
      setStoredSessionToken(res.token);
      qc.setQueryData(["auth"], res.user);
    },
  });
}

export function useGoogleLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (credential: string) => apiClient.loginWithGoogle(credential),
    onSuccess: (res) => {
      setStoredSessionToken(res.token);
      qc.setQueryData(["auth"], res.user);
    },
  });
}

export function useOwnerLogin() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: { token: string; email?: string; name?: string }) =>
      apiClient.loginAsOwner(payload),
    onSuccess: (res) => {
      setStoredSessionToken(res.token);
      qc.setQueryData(["auth"], res.user);
    },
  });
}

export function useApplyReferral() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (code: string) => apiClient.applyReferral(code),
    onSuccess: (user) => {
      qc.setQueryData(["auth"], user);
    },
  });
}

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
