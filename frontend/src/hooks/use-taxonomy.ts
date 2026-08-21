"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { api, knowledgeGraphKeys, taxonomyKeys } from "@/lib/api";
import type { TaxonomyCategoryInput } from "@/types";

export function useTaxonomyQuery() {
  return useQuery({
    queryKey: taxonomyKeys.all,
    queryFn: api.getTaxonomy,
  });
}

function useInvalidateAfterTaxonomyChange() {
  const queryClient = useQueryClient();
  return () => {
    queryClient.invalidateQueries({ queryKey: taxonomyKeys.all });
    // The running pipeline's TaxonomyGraph is rebuilt on every mutation too, so the
    // Knowledge Graph admin page's schema view goes stale in lockstep with this.
    queryClient.invalidateQueries({ queryKey: knowledgeGraphKeys.all });
  };
}

export function useAddTaxonomyCategory() {
  const invalidate = useInvalidateAfterTaxonomyChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: (body: TaxonomyCategoryInput) => api.addTaxonomyCategory(body),
    onSuccess: (result, variables) => {
      invalidate();
      announce(`Added category "${variables.classpath}". ${result.total_categories} categories now effective.`);
    },
    onError: () => announce("Adding the category failed. Please try again."),
  });
}

export function useUploadTaxonomy() {
  const invalidate = useInvalidateAfterTaxonomyChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: ({ file, mode }: { file: File; mode: "replace" | "merge" }) => api.uploadTaxonomy(file, mode),
    onSuccess: (result) => {
      invalidate();
      announce(`Taxonomy updated: ${result.total_categories} categories now effective.`);
    },
    onError: () => announce("Taxonomy upload failed. Please try again."),
  });
}

export function useResetTaxonomy() {
  const invalidate = useInvalidateAfterTaxonomyChange();
  const announce = useLiveAnnouncer();

  return useMutation({
    mutationFn: () => api.resetTaxonomy(),
    onSuccess: (result) => {
      invalidate();
      announce(`Taxonomy reset to the default ${result.total_categories} categories.`);
    },
    onError: () => announce("Taxonomy reset failed. Please try again."),
  });
}
