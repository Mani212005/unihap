"use client";

import { AlertTriangle, CheckCircle2, Loader2, RotateCcw, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Modal } from "@/components/ui/modal";
import { Skeleton } from "@/components/ui/skeleton";
import { useCatalogSourceQuery, useClearCatalog, useResetCatalog, useUploadCatalog } from "@/hooks/use-catalog-source";

export function DataSourcePanel() {
  const source = useCatalogSourceQuery();
  const upload = useUploadCatalog();
  const reset = useResetCatalog();
  const clear = useClearCatalog();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [confirmClearOpen, setConfirmClearOpen] = useState(false);

  // `upload.isPending`/`reset.isPending` now only cover the fast "parse the file"
  // request/response round-trip - the real 12-layer pipeline run continues in the
  // background afterward, tracked by `source.data.is_processing` instead.
  const isProcessing = Boolean(source.data?.is_processing);
  const running = upload.isPending || reset.isPending || clear.isPending || isProcessing;

  function handleConfirmClear() {
    clear.mutate(undefined, { onSuccess: () => setConfirmClearOpen(false) });
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) upload.mutate(file);
  }

  if (source.isLoading || !source.data) {
    return <Skeleton className="h-[72px] w-full" />;
  }

  const { loaded } = source.data;

  return (
    <Card className="px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div>
            <div className="flex items-center gap-2">
              <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Data Source</p>
              <Badge tone={!loaded ? "pending" : source.data.is_bundled_sample ? "neutral" : "pending"}>
                {!loaded ? "None loaded" : source.data.is_bundled_sample ? "Bundled sample" : "Custom upload"}
              </Badge>
            </div>
            <p className="mt-1 font-mono text-sm text-text-primary">{loaded ? source.data.filename : "No catalog uploaded yet"}</p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4">
          {upload.isPending || reset.isPending || clear.isPending ? (
            <span className="flex items-center gap-2 text-sm font-semibold text-brand-text">
              <Loader2 size={15} className="animate-spin" />
              Uploading…
            </span>
          ) : isProcessing ? (
            <span className="flex items-center gap-2 text-sm font-semibold text-brand-text">
              <Loader2 size={15} className="animate-spin" />
              Processing {source.data.processing_completed.toLocaleString()} /{" "}
              {source.data.processing_total.toLocaleString()} records…
            </span>
          ) : source.data.processing_failed ? (
            <span className="flex items-center gap-2 text-xs font-semibold text-status-rejected-text">
              <AlertTriangle size={14} />
              Processing failed - upload again to retry.
            </span>
          ) : loaded ? (
            <span className="flex items-center gap-2 text-xs text-text-muted">
              <CheckCircle2 size={14} className="text-status-approved-text" />
              {source.data.total_processed.toLocaleString()} processed in {source.data.execution_time_seconds}s ·{" "}
              {source.data.auto_approved_count} auto-approved · {source.data.needs_review_count} needs review ·{" "}
              {source.data.rejected_count} rejected
            </span>
          ) : (
            <span className="text-xs text-text-muted">Upload a CSV/XLSX file, or load the bundled sample, to run the 12-layer pipeline.</span>
          )}

          <div className="flex items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.xlsx"
              className="hidden"
              onChange={handleFileChange}
              aria-hidden="true"
              tabIndex={-1}
            />
            <Button
              variant="outline"
              size="sm"
              disabled={running}
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={14} />
              Upload &amp; re-run
            </Button>
            <Button
              variant="ghost"
              size="sm"
              disabled={running || source.data.is_bundled_sample}
              onClick={() => reset.mutate()}
            >
              <RotateCcw size={14} />
              Reset to sample
            </Button>
            <Button
              variant="critical"
              size="sm"
              disabled={running || !loaded}
              onClick={() => setConfirmClearOpen(true)}
            >
              <Trash2 size={14} />
              Clear
            </Button>
          </div>
        </div>
      </div>
      {(upload.isError || reset.isError || clear.isError) && (
        <p className="mt-3 text-xs font-semibold text-status-rejected-text">
          {upload.error instanceof Error
            ? upload.error.message
            : reset.error instanceof Error
              ? reset.error.message
              : clear.error instanceof Error
                ? clear.error.message
                : "Something went wrong."}
        </p>
      )}
      <Modal open={confirmClearOpen} onClose={() => setConfirmClearOpen(false)} title="Clear all data?">
        <p className="text-sm text-text-muted">
          This removes the loaded catalog and all review progress. This can&apos;t be undone. Upload a file or
          reset to the bundled sample to start again.
        </p>
        <div className="mt-5 flex items-center justify-end gap-2">
          <Button variant="ghost" size="sm" disabled={clear.isPending} onClick={() => setConfirmClearOpen(false)}>
            Cancel
          </Button>
          <Button variant="critical" size="sm" disabled={clear.isPending} onClick={handleConfirmClear}>
            {clear.isPending ? <Loader2 size={14} className="animate-spin" /> : <Trash2 size={14} />}
            Clear all data
          </Button>
        </div>
      </Modal>
    </Card>
  );
}
