"use client";

import { useQuery } from "@tanstack/react-query";
import { api, knowledgeGraphKeys } from "@/lib/api";

export function useKnowledgeGraphSchemasQuery() {
  return useQuery({
    queryKey: knowledgeGraphKeys.all,
    queryFn: api.getKnowledgeGraphSchemas,
    staleTime: 5 * 60_000,
  });
}
