import { createColumnHelper } from "@tanstack/react-table";
import Link from "next/link";
import { ConfidenceMeter } from "@/components/common/confidence-meter";
import { StatusBadge } from "@/components/common/status-badge";
import { Checkbox } from "@/components/ui/checkbox";
import { formatDate, formatPct } from "@/lib/format";
import type { ProductSummary } from "@/types";

const columnHelper = createColumnHelper<ProductSummary>();

interface BuildColumnsArgs {
  selected: Set<string>;
  allSelected: boolean;
  onToggleRow: (id: string) => void;
  onToggleAll: () => void;
}

function textCell(value: string | null) {
  return <span className="text-sm text-text-muted">{value || "—"}</span>;
}

export function buildColumns({ selected, allSelected, onToggleRow, onToggleAll }: BuildColumnsArgs) {
  return [
    columnHelper.display({
      id: "select",
      header: () => <Checkbox checked={allSelected} onChange={onToggleAll} aria-label="Select all rows on this page" />,
      cell: ({ row }) => (
        <Checkbox
          checked={selected.has(row.original.id)}
          onChange={() => onToggleRow(row.original.id)}
          onClick={(e) => e.stopPropagation()}
          aria-label={`Select ${row.original.name}`}
          className="relative z-10"
        />
      ),
      enableHiding: false,
    }),
    columnHelper.accessor("name", {
      header: "Product",
      cell: ({ row }) => (
        <div className="min-w-0">
          <Link
            href={`/catalog/${row.original.id}`}
            className="static truncate text-sm font-semibold text-text-primary after:absolute after:inset-0 hover:text-brand-text"
          >
            {row.original.name}
          </Link>
          <p className="truncate font-mono text-xs text-text-faint">{row.original.sku}</p>
        </div>
      ),
      enableHiding: false,
    }),
    columnHelper.accessor("sku", { header: "SKU", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("mpn", { header: "MPN", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("brand", { header: "Brand", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("manufacturer", { header: "Manufacturer", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("department", { header: "Department", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("category_class", { header: "Class", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("fine_category", { header: "Fine Category", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("classpath", {
      header: "Classification",
      cell: (info) => <span className="text-xs text-text-muted">{info.getValue()}</span>,
    }),
    columnHelper.accessor("confidence", {
      header: "Confidence",
      cell: (info) => <ConfidenceMeter confidence={info.getValue()} />,
    }),
    columnHelper.accessor("status", {
      header: "Status",
      cell: (info) => <StatusBadge status={info.getValue()} />,
    }),
    columnHelper.display({
      id: "evidence",
      header: "Evidence",
      cell: ({ row }) => (
        <span className="font-mono tabular text-xs text-text-muted">
          {row.original.evidence_count}/{row.original.attribute_count}
        </span>
      ),
    }),
    columnHelper.accessor("manufacturer_confidence", {
      header: "Manufacturer Confidence",
      cell: (info) => <span className="font-mono tabular text-xs text-text-muted">{formatPct(info.getValue() * 100)}</span>,
    }),
    columnHelper.accessor("lov_conformance_pct", {
      header: "LOV Conformance",
      cell: (info) => <span className="font-mono tabular text-xs text-text-muted">{formatPct(info.getValue())}</span>,
    }),
    columnHelper.accessor("provenance_coverage_pct", {
      header: "Provenance Coverage",
      cell: (info) => <span className="font-mono tabular text-xs text-text-muted">{formatPct(info.getValue())}</span>,
    }),
    columnHelper.accessor("manufacturer_domain", { header: "Manufacturer Domain", cell: (info) => textCell(info.getValue()) }),
    columnHelper.accessor("spec_source_url", {
      header: "Spec Source URL",
      cell: (info) =>
        info.getValue() ? (
          <a
            href={info.getValue() ?? undefined}
            target="_blank"
            rel="noreferrer"
            className="relative z-10 truncate text-xs text-brand-text hover:underline"
          >
            {info.getValue()}
          </a>
        ) : (
          textCell(null)
        ),
    }),
    columnHelper.accessor("image_count", {
      header: "Images",
      cell: (info) => <span className="font-mono tabular text-xs text-text-muted">{info.getValue()}</span>,
    }),
    columnHelper.accessor("spec_sheet_count", {
      header: "Spec Sheets",
      cell: (info) => <span className="font-mono tabular text-xs text-text-muted">{info.getValue()}</span>,
    }),
    columnHelper.accessor("created_at", { header: "Created At", cell: (info) => textCell(formatDate(info.getValue())) }),
    columnHelper.accessor("updated_at", { header: "Updated At", cell: (info) => textCell(formatDate(info.getValue())) }),
  ];
}
