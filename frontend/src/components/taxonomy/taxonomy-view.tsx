"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { AddCategoryForm } from "@/components/taxonomy/add-category-form";
import { TaxonomyTable } from "@/components/taxonomy/taxonomy-table";
import { TaxonomyUploadPanel } from "@/components/taxonomy/taxonomy-upload-panel";
import { ErrorState } from "@/components/common/error-state";
import { ScrollReveal } from "@/components/common/scroll-reveal";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useTaxonomyQuery } from "@/hooks/use-taxonomy";

export function TaxonomyView() {
  const { data, isLoading, isError } = useTaxonomyQuery();
  const [addOpen, setAddOpen] = useState(false);

  return (
    <div>
      <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[32px] font-bold text-text-primary">Taxonomy</h1>
          <p className="mt-1 text-sm text-text-muted">
            Upload a taxonomy reference file or add categories by hand. Classification and attribute extraction run
            against whatever taxonomy is currently effective here.
          </p>
        </div>
        <Button onClick={() => setAddOpen(true)}>
          <Plus size={15} />
          Add Category
        </Button>
      </div>

      {isError ? (
        <ErrorState
          title="Can't reach the UniHAP API"
          description="Start the backend so the taxonomy admin page has live data to show."
          hint="uv run unihap api"
        />
      ) : isLoading || !data ? (
        <div className="space-y-4">
          <Skeleton className="h-20 w-full" />
          <Skeleton className="h-96 w-full" />
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          <ScrollReveal>
            <TaxonomyUploadPanel data={data} />
          </ScrollReveal>
          <ScrollReveal delay={0.05}>
            <TaxonomyTable categories={data.categories} />
          </ScrollReveal>
        </div>
      )}

      <AddCategoryForm open={addOpen} onClose={() => setAddOpen(false)} />
    </div>
  );
}
