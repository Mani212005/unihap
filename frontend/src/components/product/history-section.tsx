import {
  AlertTriangle,
  FileText,
  FolderTree,
  Image as ImageIcon,
  ListChecks,
  Search,
  Sparkles,
  Tag,
  UserCheck,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Disclosure, DisclosureButton, DisclosurePanel } from "@/components/ui/disclosure";
import { formatConfidence } from "@/lib/format";
import { cn } from "@/lib/utils";

interface LayerMeta {
  label: string;
  icon: LucideIcon;
}

const LAYER_META: Record<string, LayerMeta> = {
  "1": { label: "Entity Resolution", icon: Tag },
  "2": { label: "Classification", icon: FolderTree },
  "4": { label: "Source Discovery", icon: Search },
  "5": { label: "Document Parsing", icon: FileText },
  "6": { label: "Attribute Extraction", icon: ListChecks },
  "8": { label: "Description Synthesis", icon: Sparkles },
  "10": { label: "Active Learning", icon: UserCheck },
  "11": { label: "Asset Linking", icon: ImageIcon },
};

const CONFIDENCE_SUFFIX = /\s*\(conf:\s*([\d.]+)\)\s*$/;

interface ParsedEntry {
  label: string;
  icon: LucideIcon;
  text: string;
  confidence?: number;
  isWarning: boolean;
}

function parseEntry(entry: string): ParsedEntry {
  const layerMatch = entry.match(/^L(\d+)\s+\S+:\s*(.*)$/);
  if (layerMatch) {
    const [, layerNum, rest] = layerMatch;
    const meta = LAYER_META[layerNum] ?? { label: `Layer ${layerNum}`, icon: FileText };
    const confMatch = rest.match(CONFIDENCE_SUFFIX);
    const confidence = confMatch ? Number(confMatch[1]) : undefined;
    const text = confMatch ? rest.slice(0, confMatch.index).trim() : rest;
    return { label: meta.label, icon: meta.icon, text, confidence, isWarning: false };
  }

  if (/^Human rejection/i.test(entry)) {
    return { label: "Human Review", icon: XCircle, text: entry, isWarning: true };
  }
  if (/^Human correction/i.test(entry)) {
    return { label: "Human Review", icon: UserCheck, text: entry, isWarning: false };
  }
  if (/exceeded/i.test(entry)) {
    return { label: "Validation Warning", icon: AlertTriangle, text: entry, isWarning: true };
  }
  return { label: "Note", icon: FileText, text: entry, isWarning: false };
}

export function HistorySection({ entries }: { entries: string[] }) {
  return (
    <Disclosure>
      <div className="p-5">
        <DisclosureButton>
          <span className="text-sm font-semibold uppercase tracking-wide text-text-muted">
            History ({entries.length} events)
          </span>
        </DisclosureButton>
        <DisclosurePanel className="pt-4">
          <ol className="flex flex-col">
            {entries.map((entry, i) => {
              const parsed = parseEntry(entry);
              const Icon = parsed.icon;
              const isLast = i === entries.length - 1;
              return (
                <li key={i} className="flex gap-3">
                  <div className="flex flex-col items-center">
                    <span
                      className={cn(
                        "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border",
                        parsed.isWarning
                          ? "border-status-rejected/40 bg-status-rejected-bg text-status-rejected-text"
                          : "border-border bg-bg-subtle text-text-muted",
                      )}
                    >
                      <Icon size={13} />
                    </span>
                    {!isLast && <span className="w-px flex-1 bg-border" aria-hidden="true" />}
                  </div>
                  <div className="min-w-0 flex-1 pb-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold uppercase tracking-wide text-text-primary">
                        {parsed.label}
                      </span>
                      {parsed.confidence !== undefined && (
                        <Badge
                          tone={parsed.confidence >= 0.9 ? "approved" : parsed.confidence >= 0.7 ? "pending" : "rejected"}
                          className="font-mono tabular"
                        >
                          {formatConfidence(parsed.confidence)}
                        </Badge>
                      )}
                    </div>
                    <p className="mt-0.5 text-sm leading-relaxed text-text-muted">{parsed.text}</p>
                  </div>
                </li>
              );
            })}
          </ol>
        </DisclosurePanel>
      </div>
    </Disclosure>
  );
}
