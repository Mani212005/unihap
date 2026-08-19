"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { api, schemaOrgPreviewKeys, systemConfigKeys } from "@/lib/api";
import type { ScaleBenchmarkRequest } from "@/types";

export function useSystemConfigQuery() {
  return useQuery({
    queryKey: systemConfigKeys.all,
    queryFn: api.getSystemConfig,
    staleTime: 60_000,
  });
}

export function useRunScaleBenchmark() {
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: (body: ScaleBenchmarkRequest) => api.runScaleBenchmark(body),
    onSuccess: (result) =>
      announce(
        `Benchmark complete: ${result.throughput_skus_per_sec.toLocaleString()} SKUs/sec, ${result.meets_10x_goal ? "meets" : "does not meet"} the 10x goal.`,
      ),
    onError: () => announce("Scale benchmark failed. Please try again."),
  });
}

export function useSchemaOrgPreviewQuery() {
  return useQuery({
    queryKey: schemaOrgPreviewKeys.all,
    queryFn: api.getSchemaOrgPreview,
  });
}

export function useDownloadSchemaOrgBatch() {
  const announce = useLiveAnnouncer();
  return useMutation({
    mutationFn: () => api.downloadSchemaOrgBatch(),
    onSuccess: () => announce("Schema.org JSON-LD batch downloaded."),
    onError: () => announce("Schema.org export failed. Please try again."),
  });
}
