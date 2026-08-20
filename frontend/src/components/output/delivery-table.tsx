"use client";

import { PackageSearch } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";

interface DeliveryTableProps {
  columns: string[];
  rows: Record<string, string>[];
}

export function DeliveryTable({ columns, rows }: DeliveryTableProps) {
  if (rows.length === 0) {
    return <EmptyState icon={PackageSearch} title="No records to preview" description="Load a catalog to see the delivery export." />;
  }

  return (
    <div className="overflow-x-auto rounded-2xl border border-border">
      <table className="w-max min-w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-border bg-bg-subtle">
            {columns.map((column, index) => (
              <th
                key={column}
                className={
                  index === 0
                    ? "sticky left-0 z-10 whitespace-nowrap border-r border-border bg-bg-subtle px-4 py-3 text-xs font-semibold uppercase tracking-wide text-text-muted"
                    : "whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase tracking-wide text-text-muted"
                }
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex} className="border-b border-border last:border-0 hover:bg-bg-subtle">
              {columns.map((column, index) => (
                <td
                  key={column}
                  className={
                    index === 0
                      ? "sticky left-0 z-10 max-w-[220px] truncate border-r border-border bg-bg px-4 py-3 font-mono text-xs text-text-primary"
                      : "max-w-[220px] truncate px-4 py-3 text-xs text-text-muted"
                  }
                  title={row[column] || undefined}
                >
                  {row[column] || <span className="text-text-faint">—</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
