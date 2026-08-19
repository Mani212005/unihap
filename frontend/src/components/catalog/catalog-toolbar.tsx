"use client";

import { Download, Loader2 } from "lucide-react";
import { StatusFilterChips } from "@/components/catalog/status-filter-chips";
import { SearchInput } from "@/components/common/search-input";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useDownloadDeliveryCsv } from "@/hooks/use-catalog-source";
import { SORT_OPTIONS } from "@/lib/constants";
import type { CatalogFilterStatus } from "@/types";

interface CatalogToolbarProps {
  search: string;
  onSearchChange: (value: string) => void;
  status: CatalogFilterStatus;
  onStatusChange: (value: CatalogFilterStatus) => void;
  sort: string;
  onSortChange: (value: string) => void;
}

export function CatalogToolbar({ search, onSearchChange, status, onStatusChange, sort, onSortChange }: CatalogToolbarProps) {
  const downloadCsv = useDownloadDeliveryCsv();

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <SearchInput
          value={search}
          onChange={onSearchChange}
          label="Search catalog"
          placeholder="Search by SKU, name, or brand…"
          className="min-w-[240px] flex-1"
        />
        <Select value={sort} onChange={(e) => onSortChange(e.target.value)} aria-label="Sort products">
          {SORT_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
        <Button variant="outline" size="md" disabled={downloadCsv.isPending} onClick={() => downloadCsv.mutate()}>
          {downloadCsv.isPending ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}
          Download 252-Col CSV
        </Button>
      </div>
      <StatusFilterChips value={status} onChange={onStatusChange} />
    </div>
  );
}
