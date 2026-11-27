import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../lib/api-client";
import type { Conversation } from "../types/api";

export function useConversations(params?: {
  archived?: boolean;
  starred?: boolean;
  project_id?: string;
}) {
  return useQuery({
    queryKey: ["conversations", params ?? {}],
    queryFn: () => apiClient.listConversations(params),
  });
}

export function useConversation(id: string | undefined) {
  return useQuery({
    queryKey: ["conversation", id],
    queryFn: () => apiClient.getConversation(id!),
    enabled: Boolean(id),
  });
}

export function useUpdateConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      payload,
    }: {
      id: string;
      payload: Partial<
        Pick<Conversation, "title" | "model_id" | "provider_id" | "is_archived" | "is_starred" | "project_id">
      >;
    }) => apiClient.updateConversation(id, payload),
    onMutate: async ({ id, payload }) => {
      await qc.cancelQueries({ queryKey: ["conversations"] });
      const prevLists = qc.getQueriesData<Conversation[]>({ queryKey: ["conversations"] });
      for (const [key, list] of prevLists) {
        if (!list) continue;
        qc.setQueryData<Conversation[]>(
          key,
          list.map((c) => (c.id === id ? { ...c, ...payload } : c))
        );
      }
      return { prevLists };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prevLists) {
        for (const [key, data] of ctx.prevLists) {
          qc.setQueryData(key, data);
        }
      }
    },
    onSettled: (_data, _err, { id }) => {
      qc.invalidateQueries({ queryKey: ["conversations"] });
      qc.invalidateQueries({ queryKey: ["conversation", id] });
    },
  });
}

export function useDeleteConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiClient.deleteConversation(id),
    onMutate: async (id) => {
      await qc.cancelQueries({ queryKey: ["conversations"] });
      const prevLists = qc.getQueriesData<Conversation[]>({ queryKey: ["conversations"] });
      for (const [key, list] of prevLists) {
        if (!list) continue;
        qc.setQueryData<Conversation[]>(
          key,
          list.filter((c) => c.id !== id)
        );
      }
      return { prevLists };
    },
    onError: (_err, _vars, ctx) => {
      if (ctx?.prevLists) {
        for (const [key, data] of ctx.prevLists) {
          qc.setQueryData(key, data);
        }
      }
    },
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}

export function useClearConversation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => apiClient.clearConversation(id),
    onSuccess: (detail) => {
      qc.setQueryData(["conversation", detail.id], detail);
      qc.invalidateQueries({ queryKey: ["conversations"] });
    },
  });
}
