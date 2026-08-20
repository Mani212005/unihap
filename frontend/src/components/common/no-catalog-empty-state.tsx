import { UploadCloud } from "lucide-react";
import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface NoCatalogEmptyStateProps {
  description?: string;
}

/** Shown on any page that needs a loaded catalog before it has anything real to display -
 * points the user at the Catalog page's upload control rather than an empty/broken table. */
export function NoCatalogEmptyState({ description }: NoCatalogEmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-4 rounded-2xl border border-dashed border-border bg-bg-subtle px-6 py-16 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-bg">
        <UploadCloud size={22} className="text-text-faint" />
      </span>
      <div>
        <p className="text-sm font-semibold text-text-primary">No catalog loaded</p>
        <p className="mt-1 max-w-sm text-sm text-text-muted">
          {description ?? "Upload your own product catalog to populate this page."}
        </p>
      </div>
      <Link href="/catalog" className={cn(buttonVariants({ variant: "primary", size: "sm" }))}>
        Go to Catalog to upload
      </Link>
    </div>
  );
}
