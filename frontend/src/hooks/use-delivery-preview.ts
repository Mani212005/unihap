"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, deliveryPreviewKeys } from "@/lib/api";

export function useDeliveryPreviewQuery(page: number, limit: number) {
  return useQuery({
    queryKey: deliveryPreviewKeys.page({ page, limit }),
    queryFn: () => api.getDeliveryPreview({ page, limit }),
    placeholderData: keepPreviousData,
  });
}
