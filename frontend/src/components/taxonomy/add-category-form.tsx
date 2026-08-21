"use client";

import { Plus, Trash2 } from "lucide-react";
import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { useAddTaxonomyCategory } from "@/hooks/use-taxonomy";

interface AttributeRow {
  key: string;
  label: string;
  values: string;
  uom: string;
}

function emptyRow(key: string): AttributeRow {
  return { key, label: "", values: "", uom: "" };
}

export function AddCategoryForm({ open, onClose }: { open: boolean; onClose: () => void }) {
  const addCategory = useAddTaxonomyCategory();
  const rowIdBase = useId();
  const [classpath, setClasspath] = useState("");
  const [rows, setRows] = useState<AttributeRow[]>([emptyRow(`${rowIdBase}-0`)]);
  const [formError, setFormError] = useState<string | null>(null);

  function reset() {
    setClasspath("");
    setRows([emptyRow(`${rowIdBase}-0`)]);
    setFormError(null);
  }

  function handleClose() {
    reset();
    onClose();
  }

  function updateRow(key: string, patch: Partial<AttributeRow>) {
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)));
  }

  function addRow() {
    setRows((prev) => [...prev, emptyRow(`${rowIdBase}-${prev.length}`)]);
  }

  function removeRow(key: string) {
    setRows((prev) => (prev.length > 1 ? prev.filter((r) => r.key !== key) : prev));
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);

    const segments = classpath.split(">").map((s) => s.trim());
    if (segments.length !== 3 || segments.some((s) => !s)) {
      setFormError('Classpath must have exactly 3 segments separated by ">" (Department>Class>Fine Category).');
      return;
    }

    const attributes = rows
      .filter((r) => r.label.trim())
      .map((r) => ({
        label: r.label.trim(),
        values: r.values
          .split(",")
          .map((v) => v.trim())
          .filter(Boolean),
        uom: r.uom.trim() || undefined,
      }));

    addCategory.mutate(
      { classpath: classpath.trim(), attributes },
      { onSuccess: handleClose },
    );
  }

  return (
    <Modal open={open} onClose={handleClose} title="Add Category">
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="new-category-classpath" className="text-xs font-semibold uppercase tracking-wide text-text-muted">
            Classpath
          </label>
          <Input
            id="new-category-classpath"
            value={classpath}
            onChange={(e) => setClasspath(e.target.value)}
            placeholder="Department>Class>Fine Category"
            disabled={addCategory.isPending}
          />
        </div>

        <div className="flex flex-col gap-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Attributes</p>
          {rows.map((row) => (
            <div key={row.key} className="flex flex-col gap-2 rounded-lg border border-border p-3">
              <div className="flex items-center justify-between gap-2">
                <Input
                  value={row.label}
                  onChange={(e) => updateRow(row.key, { label: e.target.value })}
                  placeholder="Attribute label (e.g. Series)"
                  disabled={addCategory.isPending}
                  className="h-9"
                />
                <button
                  type="button"
                  aria-label="Remove attribute"
                  onClick={() => removeRow(row.key)}
                  disabled={rows.length === 1 || addCategory.isPending}
                  className="flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-status-rejected-bg hover:text-status-rejected-text disabled:pointer-events-none disabled:opacity-30"
                >
                  <Trash2 size={14} />
                </button>
              </div>
              <Input
                value={row.values}
                onChange={(e) => updateRow(row.key, { values: e.target.value })}
                placeholder="Allowed values, comma separated"
                disabled={addCategory.isPending}
                className="h-9"
              />
              <Input
                value={row.uom}
                onChange={(e) => updateRow(row.key, { uom: e.target.value })}
                placeholder="UOM (optional)"
                disabled={addCategory.isPending}
                className="h-9"
              />
            </div>
          ))}
          <Button type="button" variant="ghost" size="sm" onClick={addRow} disabled={addCategory.isPending}>
            <Plus size={14} />
            Add attribute row
          </Button>
        </div>

        {(formError || addCategory.isError) && (
          <p className="text-xs font-semibold text-status-rejected-text">
            {formError ?? (addCategory.error instanceof Error ? addCategory.error.message : "Something went wrong.")}
          </p>
        )}

        <Button type="submit" disabled={addCategory.isPending || !classpath.trim()}>
          Add Category
        </Button>
      </form>
    </Modal>
  );
}
