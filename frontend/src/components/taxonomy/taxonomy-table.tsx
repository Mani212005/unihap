"use client";

import { FolderTree } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Badge } from "@/components/ui/badge";
import type { TaxonomyCategoryEntry } from "@/types";

export function TaxonomyTable({ categories }: { categories: TaxonomyCategoryEntry[] }) {
  if (categories.length === 0) {
    return (
      <EmptyState
        icon={FolderTree}
        title="No taxonomy categories loaded"
        description="Upload a taxonomy file or add a category by hand to get started."
      />
    );
  }

  return (
    <div className="overflow-x-auto rounded-2xl border border-border">
      <table className="w-full min-w-[720px] border-collapse text-left">
        <thead>
          <tr className="border-b border-border bg-bg-subtle">
            <th className="w-[34%] whitespace-nowrap px-4 py-3 text-xs font-semibold uppercase tracking-wide text-text-muted">
              Classpath
            </th>
            <th className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-text-muted">Attributes</th>
          </tr>
        </thead>
        <tbody>
          {categories.map((cat) => (
            <tr key={cat.classpath} className="border-b border-border last:border-0 hover:bg-bg-subtle/50">
              <td className="px-4 py-3.5 align-top font-mono text-xs text-text-primary">
                {cat.classpath.split(">").join(" > ")}
              </td>
              <td className="px-4 py-3.5 align-top">
                {cat.attributes.length === 0 ? (
                  <span className="text-xs text-text-faint">No attribute schema defined</span>
                ) : (
                  <div className="flex flex-col gap-2">
                    {cat.attributes.map((attr) => (
                      <div key={attr.label} className="flex flex-wrap items-center gap-1.5">
                        <span className="text-xs font-semibold text-text-primary">{attr.label}</span>
                        {attr.uom && <Badge tone="neutral">{attr.uom}</Badge>}
                        {attr.values.slice(0, 5).map((v) => (
                          <Badge key={v} tone="approved">
                            {v}
                          </Badge>
                        ))}
                        {attr.values.length > 5 && <Badge tone="neutral">+{attr.values.length - 5} more</Badge>}
                        {attr.values.length === 0 && <span className="text-xs text-text-faint">no values yet</span>}
                      </div>
                    ))}
                  </div>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
