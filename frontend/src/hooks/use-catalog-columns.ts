"use client";

import { useCallback } from "react";
import { useLocalStorageValue } from "@/hooks/use-local-storage";
import {
  CATALOG_COLUMNS,
  CATALOG_COLUMNS_STORAGE_KEY,
  DEFAULT_VISIBLE_CATALOG_COLUMNS,
} from "@/lib/catalog-columns";

const VALID_IDS = new Set(CATALOG_COLUMNS.map((c) => c.id));

function parseVisibleColumns(raw: string): string[] {
  const parsed = JSON.parse(raw);
  if (!Array.isArray(parsed)) return DEFAULT_VISIBLE_CATALOG_COLUMNS;
  const ids = parsed.filter((id): id is string => typeof id === "string" && VALID_IDS.has(id));
  return ids.length > 0 ? ids : DEFAULT_VISIBLE_CATALOG_COLUMNS;
}

export function useCatalogColumns() {
  const [visibleIds, setVisibleIds] = useLocalStorageValue<string[]>(
    CATALOG_COLUMNS_STORAGE_KEY,
    DEFAULT_VISIBLE_CATALOG_COLUMNS,
    parseVisibleColumns,
    (v) => JSON.stringify(v),
  );

  const visibleSet = new Set(visibleIds);

  const toggle = useCallback(
    (id: string) => {
      setVisibleIds(visibleSet.has(id) ? visibleIds.filter((v) => v !== id) : [...visibleIds, id]);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [visibleIds, setVisibleIds],
  );

  const showAll = useCallback(() => setVisibleIds(CATALOG_COLUMNS.map((c) => c.id)), [setVisibleIds]);
  const resetToDefault = useCallback(
    () => setVisibleIds(DEFAULT_VISIBLE_CATALOG_COLUMNS),
    [setVisibleIds],
  );

  return { visibleIds, visibleSet, toggle, showAll, resetToDefault };
}
