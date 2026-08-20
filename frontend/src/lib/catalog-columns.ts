export interface CatalogColumnDef {
  id: string;
  label: string;
  group: "Identifiers" | "Taxonomy" | "Quality" | "Source & Assets" | "Timestamps";
}

// Every optional column the catalog table can show, sourced from `ProductSummary` (the
// flat projection of `EnrichedProductRecord` served by GET /api/v1/products). "select"
// and "name" are pinned columns rendered unconditionally and are not part of this list.
export const CATALOG_COLUMNS: CatalogColumnDef[] = [
  { id: "sku", label: "SKU", group: "Identifiers" },
  { id: "mpn", label: "MPN", group: "Identifiers" },
  { id: "brand", label: "Brand", group: "Identifiers" },
  { id: "manufacturer", label: "Manufacturer", group: "Identifiers" },
  { id: "department", label: "Department", group: "Taxonomy" },
  { id: "category_class", label: "Class", group: "Taxonomy" },
  { id: "fine_category", label: "Fine Category", group: "Taxonomy" },
  { id: "classpath", label: "Classification", group: "Taxonomy" },
  { id: "confidence", label: "Confidence", group: "Quality" },
  { id: "status", label: "Status", group: "Quality" },
  { id: "evidence", label: "Evidence", group: "Quality" },
  { id: "manufacturer_confidence", label: "Manufacturer Confidence", group: "Quality" },
  { id: "lov_conformance_pct", label: "LOV Conformance", group: "Quality" },
  { id: "provenance_coverage_pct", label: "Provenance Coverage", group: "Quality" },
  { id: "manufacturer_domain", label: "Manufacturer Domain", group: "Source & Assets" },
  { id: "spec_source_url", label: "Spec Source URL", group: "Source & Assets" },
  { id: "image_count", label: "Images", group: "Source & Assets" },
  { id: "spec_sheet_count", label: "Spec Sheets", group: "Source & Assets" },
  { id: "created_at", label: "Created At", group: "Timestamps" },
  { id: "updated_at", label: "Updated At", group: "Timestamps" },
];

export const DEFAULT_VISIBLE_CATALOG_COLUMNS = ["brand", "classpath", "confidence", "status", "evidence"];

export const CATALOG_COLUMNS_STORAGE_KEY = "unihap.catalog_visible_columns";
