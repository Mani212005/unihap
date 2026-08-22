import type { LucideIcon } from "lucide-react";
import { FileOutput, FolderTree, Gauge, Network, PackageSearch, Settings as SettingsIcon, Share2 } from "lucide-react";

export interface NavItem {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Optional subsection heading to nest this item under within its nav group (e.g. Admin > Engineering). */
  group?: string;
}

export const NORMAL_NAV_ITEMS: NavItem[] = [
  { href: "/catalog", label: "Catalog", icon: PackageSearch },
  { href: "/output", label: "Output", icon: FileOutput },
  { href: "/syndication", label: "Syndication", icon: Share2 },
];

export const ADMIN_NAV_ITEMS: NavItem[] = [
  { href: "/taxonomy", label: "Taxonomy", icon: FolderTree },
  { href: "/knowledge-graph", label: "Knowledge Graph", icon: Network, group: "Engineering" },
  { href: "/benchmark", label: "Benchmark", icon: Gauge, group: "Engineering" },
  { href: "/settings", label: "Settings", icon: SettingsIcon },
];
