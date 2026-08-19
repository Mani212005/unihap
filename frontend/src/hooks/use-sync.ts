"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { api, syncKeys } from "@/lib/api";

export function useSyncSnippetsQuery() {
  return useQuery({
    queryKey: syncKeys.snippets,
    queryFn: api.getSyncSnippets,
  });
}

export function useGenerateSyncApiKey() {
  const queryClient = useQueryClient();
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: () => api.generateSyncApiKey(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: syncKeys.apiKey });
      queryClient.invalidateQueries({ queryKey: syncKeys.snippets });
      announce("New live API token generated.");
    },
    onError: () => announce("Failed to generate a new API token."),
  });
}

export function usePushWebhook() {
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: (webhookUrl: string) => api.pushWebhook(webhookUrl),
    onSuccess: (result) =>
      announce(result.success ? "Webhook dispatch completed successfully." : `Webhook dispatch failed: ${result.response_text}`),
    onError: () => announce("Webhook dispatch failed."),
  });
}
