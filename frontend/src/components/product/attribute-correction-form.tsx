"use client";

import { Wand2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useCuratorSettings } from "@/hooks/use-curator-settings";
import { useCorrectAttribute } from "@/hooks/use-product-mutations";
import type { AttributeOut } from "@/types";

export function AttributeCorrectionForm({ productId, attributes }: { productId: string; attributes: AttributeOut[] }) {
  const { curatorName } = useCuratorSettings();
  const correct = useCorrectAttribute();
  const [attribute, setAttribute] = useState(attributes[0]?.name ?? "");
  const [value, setValue] = useState("");

  if (attributes.length === 0) {
    return <p className="p-5 text-sm text-text-muted">No extracted attributes on this record to correct.</p>;
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!value.trim()) return;
    correct.mutate(
      { id: productId, attribute, value: value.trim(), curator: curatorName },
      { onSuccess: () => setValue("") },
    );
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-3 p-5">
      <label htmlFor="correction-attribute" className="text-xs font-semibold uppercase tracking-wide text-text-muted">
        Attribute to correct
      </label>
      <Select
        id="correction-attribute"
        value={attribute}
        onChange={(e) => setAttribute(e.target.value)}
        disabled={correct.isPending}
      >
        {attributes.map((a) => (
          <option key={a.name} value={a.name}>
            {a.name} {a.normalized_value ? `(currently: ${a.normalized_value})` : ""}
          </option>
        ))}
      </Select>

      <label htmlFor="correction-value" className="text-xs font-semibold uppercase tracking-wide text-text-muted">
        New corrected value
      </label>
      <Input
        id="correction-value"
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder="Enter the verified value…"
        disabled={correct.isPending}
      />

      <Button type="submit" variant="outline" disabled={correct.isPending || !value.trim()}>
        <Wand2 size={15} />
        Apply correction &amp; approve
      </Button>

      {correct.isError && (
        <p className="text-xs font-semibold text-status-rejected-text">
          {correct.error instanceof Error ? correct.error.message : "Correction failed."}
        </p>
      )}
    </form>
  );
}
