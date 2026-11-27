import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiClient } from "../lib/api-client";

export function useModels() {
  return useQuery({
    queryKey: ["models"],
    queryFn: apiClient.getModels,
    staleTime: 60_000,
  });
}

export function useRefreshModels() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: apiClient.refreshModels,
    onSuccess: (data) => {
      qc.setQueryData(["models"], data);
    },
  });
}
