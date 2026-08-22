"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { api, catalogSourceKeys, deliveryPreviewKeys, metricsKeys, productKeys } from "@/lib/api";
import type { CatalogSourceInfo } from "@/types";

// While a background pipeline run is in flight, poll `/catalog/source` for
// progress instead of the frontend just sitting there - this is what makes a
// long (real, rate-limited-network) run read as "working," not "broken."
const PROCESSING_POLL_INTERVAL_MS = 3000;

export function useCatalogSourceQuery() {
  return useQuery({
    queryKey: catalogSourceKeys.all,
    queryFn: api.getCatalogSource,
    refetchInterval: (query) => {
      const data = query.state.data as CatalogSourceInfo | undefined;
      return data?.is_processing ? PROCESSING_POLL_INTERVAL_MS : false;
    },
  });
}

export function useInvalidateAfterCatalogChange() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: catalogSourceKeys.all });
    queryClient.invalidateQueries({ queryKey: productKeys.all });
    queryClient.invalidateQueries({ queryKey: metricsKeys.all });
    queryClient.invalidateQueries({ queryKey: deliveryPreviewKeys.all });
  };
}

export function useUploadCatalog() {
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: (file: File) => api.uploadCatalog(file),
    onSuccess: (result) => {
      invalidate();
      announce(`${result.filename} uploaded - processing in the background.`);
    },
    onError: () => announce("Catalog upload failed. Please try again."),
  });
}

export function useResetCatalog() {
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: () => api.resetCatalogToSample(),
    onSuccess: () => {
      invalidate();
      announce("Reset to bundled sample - processing in the background.");
    },
    onError: () => announce("Reset failed. Please try again."),
  });
}

export function useClearCatalog() {
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: () => api.clearCatalog(),
    onSuccess: () => {
      invalidate();
      announce("Catalog cleared. Upload a file or reset to the bundled sample to continue.");
    },
    onError: () => announce("Clear failed. Please try again."),
  });
}

export function useDownloadDeliveryCsv() {
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: () => api.downloadDeliveryCsv(),
    onSuccess: () => announce("252-column delivery CSV downloaded."),
    onError: () => announce("CSV export failed. Please try again."),
  });
}
