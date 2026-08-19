"use client";

import { Download, Loader2 } from "lucide-react";
import { CodeBlock } from "@/components/common/code-block";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDownloadSchemaOrgBatch, useSchemaOrgPreviewQuery } from "@/hooks/use-system-settings";

export function SchemaOrgPanel() {
  const preview = useSchemaOrgPreviewQuery();
  const download = useDownloadSchemaOrgBatch();

  if (preview.isLoading || !preview.data) {
    return <Skeleton className="h-72 w-full" />;
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-text-muted">
          W3C-compliant Schema.org Product JSON-LD for SKU: <span className="font-mono text-text-primary">{preview.data.mpn}</span>
        </p>
        <Button variant="outline" size="sm" disabled={download.isPending} onClick={() => download.mutate()}>
          {download.isPending ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
          Download Batch JSON-LD
        </Button>
      </div>
      <CodeBlock code={JSON.stringify(preview.data.jsonld, null, 2)} label="json-ld" />
    </div>
  );
}
