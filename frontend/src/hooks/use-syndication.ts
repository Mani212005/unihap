"use client";

import { useQuery } from "@tanstack/react-query";
import { api, syndicationKeys } from "@/lib/api";

export function useAllChannelsQuery(productId: string | null) {
  return useQuery({
    queryKey: syndicationKeys.all(productId ?? ""),
    queryFn: () => api.getAllChannels(productId as string),
    enabled: Boolean(productId),
  });
}
