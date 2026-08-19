"use client";

import { useQuery } from "@tanstack/react-query";
import { api, benchmarkKeys } from "@/lib/api";

export function useGroundTruthBenchmarkQuery() {
  return useQuery({
    queryKey: benchmarkKeys.all,
    queryFn: api.getGroundTruthBenchmark,
  });
}
