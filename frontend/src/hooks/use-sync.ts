"use client";

import { useMutation } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { useLocalStorageString } from "@/hooks/use-local-storage";
import { api } from "@/lib/api";
import { SETTINGS_KEYS } from "@/lib/settings";

// Fetches the connector script on demand (a user-initiated "Connect" / "View script"
// action), never automatically on mount - the response embeds the full live API token
// in the script body, which should only leave the client when explicitly requested.
export function useFetchSyncScript() {
  return useMutation({ mutationFn: () => api.getSyncSnippets() });
}

// Tracks only a masked (last-4) view of the live API token across reloads. The full
// token is only ever held transiently in the panel's own state right after it's
// generated, for the one-time reveal modal - it is never written to localStorage.
export function useSyncTokenDisplay() {
  const [last4, setLast4] = useLocalStorageString(SETTINGS_KEYS.syncTokenLast4, "");
  return { last4, hasToken: last4.length > 0, setLast4 };
}

export function useGenerateSyncApiKey() {
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: () => api.generateSyncApiKey(),
    onSuccess: () => announce("New live API token generated."),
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
