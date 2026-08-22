"use client";

import { Loader2, Zap } from "lucide-react";
import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatCard } from "@/components/ui/stat-card";
import { useRunScaleBenchmark } from "@/hooks/use-system-settings";

export function ScaleEnginePanel() {
  const [workers, setWorkers] = useState(16);
  const benchmark = useRunScaleBenchmark();

  return (
    <div className="flex flex-col gap-6">
      <div>
        <p className="mb-3 text-xs font-semibold uppercase tracking-wide text-text-muted">
          10x High-Throughput Scale Engine (1.5M/mo target)
        </p>
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="worker-count" className="text-xs text-text-muted">
              Parallel worker threads (2-64)
            </label>
            <Input
              id="worker-count"
              type="number"
              min={2}
              max={64}
              step={2}
              value={workers}
              onChange={(e) => setWorkers(Number(e.target.value))}
              className="w-28"
              disabled={benchmark.isPending}
            />
          </div>
          <Button variant="primary" disabled={benchmark.isPending} onClick={() => benchmark.mutate({ workers })}>
            {benchmark.isPending ? <Loader2 size={15} className="animate-spin" /> : <Zap size={15} />}
            {benchmark.isPending ? "Benchmarking 1,000 SKUs…" : "Run Live 10x Capacity Benchmark"}
          </Button>
        </div>
      </div>

      {benchmark.data && (
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <StatCard label="Sample Size" value={`${benchmark.data.sample_size_skus.toLocaleString()} SKUs`} />
            <StatCard label="Throughput" value={`${benchmark.data.throughput_skus_per_sec.toLocaleString()}/sec`} />
            <StatCard
              label="Extrapolated Monthly"
              value={benchmark.data.extrapolated_monthly_capacity.toLocaleString()}
            />
            <StatCard label="vs Unilog Baseline" value={benchmark.data.scale_multiple_vs_unilog_baseline} />
          </div>
          <div>
            <Badge tone={benchmark.data.meets_10x_goal ? "approved" : "rejected"}>
              {benchmark.data.meets_10x_goal ? "PASSED - meets 1.5M/mo (10x) goal" : "Needs tuning - below 10x goal"}
            </Badge>
          </div>
        </div>
      )}

      {benchmark.isError && (
        <p className="text-xs font-semibold text-status-rejected-text">
          {benchmark.error instanceof Error ? benchmark.error.message : "Benchmark failed."}
        </p>
      )}
    </div>
  );
}
