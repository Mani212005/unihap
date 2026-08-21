"use client";

import { useLiveAnnouncer } from "@/components/common/live-region";
import { Chip } from "@/components/ui/chip";
import { useRole } from "@/hooks/use-role";
import type { Role } from "@/lib/roles";

const ROLE_OPTIONS: { value: Role; label: string; description: string }[] = [
  { value: "normal", label: "Normal", description: "Catalog, Output, Syndication, and Settings." },
  { value: "admin", label: "Administrator", description: "Adds Taxonomy, Knowledge Graph, Benchmark, and Sheets sync." },
];

export function RoleToggle() {
  const { role, setRole } = useRole();
  const announce = useLiveAnnouncer();

  return (
    <div className="flex flex-col gap-3 p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Role</p>
      <p className="-mt-2 text-sm text-text-faint">
        Controls which sidebar sections and settings you see on this browser. This is a display preference, not a
        real account or permission system.
      </p>
      <div className="flex flex-wrap gap-2">
        {ROLE_OPTIONS.map((option) => (
          <Chip
            key={option.value}
            type="button"
            active={role === option.value}
            onClick={() => {
              setRole(option.value);
              announce(`Role set to ${option.label}.`);
            }}
          >
            {option.label}
          </Chip>
        ))}
      </div>
      <p className="text-xs text-text-faint">{ROLE_OPTIONS.find((o) => o.value === role)?.description}</p>
    </div>
  );
}
