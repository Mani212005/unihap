import Link from "next/link";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function Header() {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-bg/90 backdrop-blur-sm" style={{ boxShadow: "var(--shadow-navbar)" }}>
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
        <Link href="/" className="text-sm font-bold uppercase tracking-[0.3em] text-text-primary">
          Uni<span className="text-brand-text">HAP</span>
        </Link>
        <Link href="/catalog" className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>
          Open Catalog
        </Link>
      </div>
    </header>
  );
}
