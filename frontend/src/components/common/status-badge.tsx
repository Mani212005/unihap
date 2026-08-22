import { AlertTriangle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { statusConfigFor } from "@/lib/status";
import type { BackendStatus } from "@/types";

const TONE_MAP: Record<BackendStatus, "approved" | "pending" | "rejected" | "neutral"> = {
  "auto-approved": "approved",
  "needs-review": "pending",
  rejected: "rejected",
  abstained: "neutral",
  pending: "neutral",
};

interface StatusBadgeProps {
  status: string;
  /** True once the catalog's background processing run has failed - a "pending"
   * row can no longer be spun as "still working" (that reads as a stuck/broken
   * spinner once the whole batch has stopped), so it's shown as "Failed" instead. */
  processingFailed?: boolean;
}

export function StatusBadge({ status, processingFailed }: StatusBadgeProps) {
  if (status === "pending" && processingFailed) {
    return (
      <Badge tone="rejected">
        <AlertTriangle size={12} strokeWidth={2.5} />
        Failed
      </Badge>
    );
  }

  const config = statusConfigFor(status);
  const Icon = config.icon;
  const tone = TONE_MAP[status as BackendStatus] ?? "neutral";

  return (
    <Badge tone={tone}>
      <Icon size={12} strokeWidth={2.5} className={status === "pending" ? "animate-spin" : undefined} />
      {config.label}
    </Badge>
  );
}
