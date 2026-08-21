"use client";

import { Loader2, RotateCcw, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { useResetTaxonomy, useUploadTaxonomy } from "@/hooks/use-taxonomy";
import type { TaxonomyListResponse } from "@/types";

export function TaxonomyUploadPanel({ data }: { data: TaxonomyListResponse }) {
  const upload = useUploadTaxonomy();
  const reset = useResetTaxonomy();
  const [mode, setMode] = useState<"replace" | "merge">("replace");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const running = upload.isPending || reset.isPending;

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (file) upload.mutate({ file, mode });
  }

  return (
    <Card className="px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Taxonomy Source</p>
            <Badge tone={data.is_customized ? "pending" : "neutral"}>
              {data.is_customized ? "Customized" : "Default"}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-text-primary">
            {data.total_categories} categories · {data.total_attributes} attribute rows
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {running && (
            <span className="flex items-center gap-2 text-sm font-semibold text-brand-text">
              <Loader2 size={15} className="animate-spin" />
              Applying…
            </span>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,.xlsx"
            className="hidden"
            onChange={handleFileChange}
            aria-hidden="true"
            tabIndex={-1}
          />
          <Select
            aria-label="Upload mode"
            value={mode}
            onChange={(e) => setMode(e.target.value as "replace" | "merge")}
            disabled={running}
          >
            <option value="replace">Replace all</option>
            <option value="merge">Merge into current</option>
          </Select>
          <Button variant="outline" size="sm" disabled={running} onClick={() => fileInputRef.current?.click()}>
            <Upload size={14} />
            Upload CSV/XLSX
          </Button>
          <Button variant="ghost" size="sm" disabled={running || !data.is_customized} onClick={() => reset.mutate()}>
            <RotateCcw size={14} />
            Reset to default
          </Button>
        </div>
      </div>
      <p className="mt-3 text-xs text-text-muted">
        One row per Classpath + Attribute: <code className="font-mono text-text-faint">Classpath | Attribute Label | Attribute Values | UOM</code>
      </p>
      {(upload.isError || reset.isError) && (
        <p className="mt-3 text-xs font-semibold text-status-rejected-text">
          {upload.error instanceof Error ? upload.error.message : reset.error instanceof Error ? reset.error.message : "Something went wrong."}
        </p>
      )}
    </Card>
  );
}
