"use client";

import { Download, Loader2 } from "lucide-react";
import { useState } from "react";
import { DeliveryTable } from "@/components/output/delivery-table";
import { ErrorState } from "@/components/common/error-state";
import { NoCatalogEmptyState } from "@/components/common/no-catalog-empty-state";
import { Pagination } from "@/components/common/pagination";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useCatalogSourceQuery, useDownloadDeliveryCsv } from "@/hooks/use-catalog-source";
import { useDeliveryPreviewQuery } from "@/hooks/use-delivery-preview";

export function OutputView() {
  const [page, setPage] = useState(1);
  const [limit, setLimit] = useState(25);
  const catalogSource = useCatalogSourceQuery();
  const noCatalogLoaded = catalogSource.data ? !catalogSource.data.loaded : false;
  const isProcessing = Boolean(catalogSource.data?.is_processing);
  const query = useDeliveryPreviewQuery(page, limit);
  const downloadCsv = useDownloadDeliveryCsv();

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[32px] font-bold text-text-primary">Output</h1>
          <p className="mt-1 text-sm text-text-muted">Preview of the 252-column delivery export.</p>
        </div>
        <Button
          variant="primary"
          disabled={downloadCsv.isPending || noCatalogLoaded || isProcessing}
          onClick={() => downloadCsv.mutate()}
          title={isProcessing ? "Still processing - wait for enrichment to finish before exporting." : undefined}
        >
          {downloadCsv.isPending ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}
          Download CSV
        </Button>
      </div>

      {noCatalogLoaded ? (
        <NoCatalogEmptyState description="Upload a catalog to preview and export the 252-column delivery grid." />
      ) : query.isError ? (
        <ErrorState
          title="Can't reach the UniHAP API"
          description="Start the backend so the export preview has live data to show."
          hint="uv run unihap api"
        />
      ) : query.isLoading || !query.data ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : (
        <>
          <DeliveryTable columns={query.data.columns} rows={query.data.rows} />
          <Pagination
            page={query.data.page}
            limit={query.data.limit}
            total={query.data.total}
            hasNext={query.data.has_next}
            onPageChange={setPage}
            onLimitChange={(next) => {
              setLimit(next);
              setPage(1);
            }}
          />
        </>
      )}
    </div>
  );
}
