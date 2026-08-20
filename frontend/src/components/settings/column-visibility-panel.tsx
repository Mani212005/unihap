"use client";

import { useLiveAnnouncer } from "@/components/common/live-region";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { useCatalogColumns } from "@/hooks/use-catalog-columns";
import { CATALOG_COLUMNS } from "@/lib/catalog-columns";

function groupColumns() {
  const groups = new Map<string, typeof CATALOG_COLUMNS>();
  for (const column of CATALOG_COLUMNS) {
    const list = groups.get(column.group) ?? [];
    list.push(column);
    groups.set(column.group, list);
  }
  return groups;
}

export function ColumnVisibilityPanel() {
  const { visibleSet, toggle, showAll, resetToDefault } = useCatalogColumns();
  const announce = useLiveAnnouncer();
  const groups = groupColumns();

  return (
    <div className="flex flex-col gap-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Catalog Columns</p>
          <p className="mt-1 text-sm text-text-faint">Choose which record fields show up in your catalog table.</p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              showAll();
              announce("Showing all catalog columns.");
            }}
          >
            Show all
          </Button>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              resetToDefault();
              announce("Catalog columns reset to default.");
            }}
          >
            Reset
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        {Array.from(groups.entries()).map(([group, columns]) => (
          <div key={group}>
            <p className="mb-2 text-[11px] font-bold uppercase tracking-wide text-text-faint">{group}</p>
            <div className="flex flex-col gap-2">
              {columns.map((column) => (
                <label key={column.id} className="flex cursor-pointer items-center gap-2.5 text-sm text-text-primary">
                  <Checkbox checked={visibleSet.has(column.id)} onChange={() => toggle(column.id)} />
                  {column.label}
                </label>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
