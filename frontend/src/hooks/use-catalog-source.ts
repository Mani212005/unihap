"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { api, catalogSourceKeys, metricsKeys, productKeys } from "@/lib/api";

export function useCatalogSourceQuery() {
  return useQuery({
    queryKey: catalogSourceKeys.all,
    queryFn: api.getCatalogSource,
  });
}

function useInvalidateAfterCatalogChange() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: catalogSourceKeys.all });
    queryClient.invalidateQueries({ queryKey: productKeys.all });
    queryClient.invalidateQueries({ queryKey: metricsKeys.all });
  };
}

export function useUploadCatalog() {
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: (file: File) => api.uploadCatalog(file),
    onSuccess: (result) => {
      invalidate();
      announce(`Pipeline re-run complete: ${result.total_processed} records processed from ${result.filename}.`);
    },
    onError: () => announce("Catalog upload failed. Please try again."),
  });
}

export function useResetCatalog() {
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: () => api.resetCatalogToSample(),
    onSuccess: (result) => {
      invalidate();
      announce(`Reset to bundled sample: ${result.total_processed} records processed.`);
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
