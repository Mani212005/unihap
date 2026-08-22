"use client";

import { AlertTriangle, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef } from "react";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { useCatalogSourceQuery, useInvalidateAfterCatalogChange } from "@/hooks/use-catalog-source";

/** Mounted once in `PageShell` so it's visible on every page, not just Catalog -
 * a catalog upload/reset now returns before the pipeline finishes, so without this
 * a user who navigates away (e.g. to Output) would see stale/empty data with no clue
 * work is still happening in the background. Also invalidates products/metrics/
 * delivery-preview the moment `is_processing` flips false->true->false, so every
 * page picks up the finished, enriched results without a manual refresh. */
export function ProcessingStatusBanner() {
  const { data } = useCatalogSourceQuery();
  const invalidate = useInvalidateAfterCatalogChange();
  const announce = useLiveAnnouncer();
  const wasProcessingRef = useRef(false);
  const initializedRef = useRef(false);

  useEffect(() => {
    if (!data) return;
    if (!initializedRef.current) {
      // First observation - just record the current state, don't treat "already
      // finished at page load" as a completion transition.
      wasProcessingRef.current = data.is_processing;
      initializedRef.current = true;
      return;
    }
    if (wasProcessingRef.current && !data.is_processing) {
      // `/catalog/source` itself just came back with the finished counts, but
      // products/metrics/delivery-preview are separate cached queries - refetch
      // them now instead of waiting for their own staleTime to elapse.
      invalidate();
      if (data.processing_failed) {
        announce(`Processing failed: ${data.processing_error ?? "unknown error"}.`);
      } else {
        announce(`Processing complete: ${data.total_processed.toLocaleString()} records enriched.`);
      }
    }
    wasProcessingRef.current = data.is_processing;
  }, [data, invalidate, announce]);

  if (!data?.loaded) return null;

  if (data.processing_failed) {
    return (
      <div className="mb-6 flex flex-wrap items-center gap-3 rounded-2xl border border-status-rejected/40 bg-status-rejected-bg px-5 py-4 text-sm text-status-rejected-text">
        <AlertTriangle size={18} className="shrink-0" />
        <span className="flex-1">
          <span className="font-semibold">Processing failed.</span>{" "}
          {data.processing_error ?? "The background pipeline run raised an unexpected error."}
        </span>
        <Link href="/catalog" className="font-semibold underline underline-offset-2 hover:no-underline">
          Go re-upload to retry
        </Link>
      </div>
    );
  }

  if (!data.is_processing) return null;

  const pct =
    data.processing_total > 0 ? Math.round((data.processing_completed / data.processing_total) * 100) : null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="mb-6 flex flex-wrap items-center gap-3 rounded-2xl border border-brand/40 bg-brand-bg px-5 py-4 text-sm font-semibold text-brand-text"
    >
      <Loader2 size={18} className="shrink-0 animate-spin" />
      <span className="flex-1">
        Processing catalog… {data.processing_completed.toLocaleString()} of{" "}
        {data.processing_total.toLocaleString()} records enriched{pct !== null ? ` (${pct}%)` : ""}. Large uploads
        with live network lookups can take several minutes - this page stays live and will update automatically
        when it&apos;s done.
      </span>
    </div>
  );
}
