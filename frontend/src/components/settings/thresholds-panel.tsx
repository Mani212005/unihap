"use client";

import { Info } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { StatCard } from "@/components/ui/stat-card";
import { useSystemConfigQuery } from "@/hooks/use-system-settings";

export function ThresholdsPanel() {
  const { data, isLoading } = useSystemConfigQuery();

  if (isLoading || !data) {
    return <Skeleton className="h-72 w-full" />;
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-start gap-2.5 rounded-lg border border-status-pending/30 bg-status-pending-bg px-3.5 py-3 text-xs text-status-pending-text">
        <Info size={15} className="mt-0.5 shrink-0" />
        <p>
          These reflect the pipeline&apos;s actual fixed configuration, read live from the running
          <code className="mx-1 rounded bg-bg px-1 py-0.5 font-mono">QualityValidator</code> and Groq call sites -
          not editable from this dashboard, since nothing downstream currently reads adjustable values for them.
        </p>
      </div>

      <div>
        <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-text-muted">
          Confidence &amp; Status Gating Thresholds
        </p>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          <StatCard label="Auto-Approved ≥" value={`${data.auto_approve_threshold_pct}%`} />
          <StatCard label="Needs-Review ≥" value={`${data.needs_review_threshold_pct}%`} />
          <StatCard label="Rejected <" value={`${data.needs_review_threshold_pct}%`} />
        </div>
      </div>

      <div>
        <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-text-muted">LLM &amp; Inference Engine</p>
        <div className="flex flex-col gap-2 text-sm text-text-primary">
          <p>
            Primary model: <span className="font-mono">{data.groq_primary_model}</span>
          </p>
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-text-muted">Fallback chain:</span>
            {data.groq_fallback_models.map((m) => (
              <Badge key={m} tone="neutral">
                {m}
              </Badge>
            ))}
          </div>
          <p>
            Extraction temperature: <span className="font-mono">{data.extraction_temperature}</span> · JSON schema
            mode: <Badge tone={data.json_schema_mode_enforced ? "approved" : "rejected"}>{data.json_schema_mode_enforced ? "Enforced" : "Off"}</Badge>
          </p>
          <p>
            Groq API key:{" "}
            <Badge tone={data.groq_api_key_configured ? "approved" : "pending"}>
              {data.groq_api_key_configured ? "Configured" : "Not configured"}
            </Badge>
          </p>
        </div>
      </div>

      <div>
        <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-text-muted">
          Domain Blocklist &amp; Anti-Scraping Rules
        </p>
        <div className="flex flex-wrap gap-1.5">
          {data.blocked_domains.map((d) => (
            <Badge key={d} tone="rejected">
              {d}
            </Badge>
          ))}
        </div>
        <p className="mt-2 text-xs text-text-faint">
          Ensures data is exclusively extracted from authorized manufacturer spec sheets and official manuals.
        </p>
      </div>
    </div>
  );
}
