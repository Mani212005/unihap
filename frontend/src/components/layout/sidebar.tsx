"use client";

import { AnimatePresence, motion } from "framer-motion";
import { LogOut, Menu, ShieldCheck, User, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { useAuth } from "@/hooks/use-auth";
import { useRole } from "@/hooks/use-role";
import { DURATION, EASE_OUT } from "@/lib/animations";
import { ADMIN_NAV_ITEMS, NORMAL_NAV_ITEMS, type NavItem } from "@/lib/nav";
import { cn } from "@/lib/utils";

function NavLink({ item, active, onNavigate }: { item: NavItem; active: boolean; onNavigate?: () => void }) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      className={cn(
        "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-semibold transition-colors",
        active ? "bg-brand-bg text-brand-text" : "text-text-muted hover:bg-bg-subtle hover:text-text-primary",
      )}
    >
      <Icon size={17} className={active ? "text-brand-text" : "text-text-faint"} />
      {item.label}
    </Link>
  );
}

interface NavSegment {
  group?: string;
  items: NavItem[];
}

function segmentByGroup(items: NavItem[]): NavSegment[] {
  const segments: NavSegment[] = [];
  for (const item of items) {
    const last = segments[segments.length - 1];
    if (last && last.group === item.group) {
      last.items.push(item);
    } else {
      segments.push({ group: item.group, items: [item] });
    }
  }
  return segments;
}

function NavGroups({ pathname, onNavigate }: { pathname: string | null; onNavigate?: () => void }) {
  const { isAdmin } = useRole();
  const isActive = (href: string) => pathname === href || Boolean(pathname?.startsWith(`${href}/`));

  return (
    <nav className="flex flex-1 flex-col gap-6 overflow-y-auto px-3 py-4">
      <div className="flex flex-col gap-1">
        {NORMAL_NAV_ITEMS.map((item) => (
          <NavLink key={item.href} item={item} active={isActive(item.href)} onNavigate={onNavigate} />
        ))}
      </div>

      {isAdmin && (
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-1.5 px-3 pb-1 text-[11px] font-bold uppercase tracking-[0.14em] text-text-faint">
            <ShieldCheck size={12} />
            Admin
          </div>
          {segmentByGroup(ADMIN_NAV_ITEMS).map((segment) =>
            segment.group ? (
              <div key={segment.group} className="flex flex-col gap-1 pt-1">
                <div className="px-3 pb-0.5 text-[10px] font-bold uppercase tracking-[0.12em] text-text-faint/70">
                  {segment.group}
                </div>
                {segment.items.map((item) => (
                  <NavLink key={item.href} item={item} active={isActive(item.href)} onNavigate={onNavigate} />
                ))}
              </div>
            ) : (
              segment.items.map((item) => (
                <NavLink key={item.href} item={item} active={isActive(item.href)} onNavigate={onNavigate} />
              ))
            ),
          )}
        </div>
      )}
    </nav>
  );
}

function AccountBar() {
  const { role, logout } = useAuth();
  const announce = useLiveAnnouncer();
  const router = useRouter();

  if (!role) return null;

  function handleLogout() {
    logout();
    announce("Logged out.");
    router.push("/");
  }

  const label = role === "admin" ? "Administrator" : "Normal User";
  const Icon = role === "admin" ? ShieldCheck : User;

  return (
    <div className="flex shrink-0 items-center justify-between gap-2 border-t border-border px-3 py-3">
      <span className="flex min-w-0 items-center gap-1.5 truncate text-xs font-semibold uppercase tracking-wide text-text-muted">
        <Icon size={14} className="shrink-0 text-brand-text" />
        <span className="truncate">{label}</span>
      </span>
      <button
        type="button"
        onClick={handleLogout}
        aria-label="Log out"
        className="flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-text-muted transition-colors hover:bg-bg-subtle hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
      >
        <LogOut size={14} />
        Log out
      </button>
    </div>
  );
}

function BrandMark() {
  return (
    <Link href="/" className="flex h-16 shrink-0 items-center px-5 text-sm font-bold uppercase tracking-[0.3em] text-text-primary">
      Uni<span className="text-brand-text">HAP</span>
    </Link>
  );
}

export function Sidebar() {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setMobileOpen(false);
    }
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [mobileOpen]);

  return (
    <>
      <aside className="hidden w-64 shrink-0 flex-col border-r border-border bg-bg md:flex">
        <BrandMark />
        <NavGroups pathname={pathname} />
        <AccountBar />
      </aside>

      <div
        className="sticky top-0 z-40 flex h-14 shrink-0 items-center justify-between border-b border-border bg-bg/90 px-4 backdrop-blur-sm md:hidden"
        style={{ boxShadow: "var(--shadow-navbar)" }}
      >
        <Link href="/" className="text-sm font-bold uppercase tracking-[0.3em] text-text-primary">
          Uni<span className="text-brand-text">HAP</span>
        </Link>
        <button
          type="button"
          aria-label="Open navigation menu"
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen(true)}
          className="flex h-10 w-10 cursor-pointer items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-bg-subtle hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
        >
          <Menu size={20} />
        </button>
      </div>

      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 md:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: DURATION.fast }}
              onClick={() => setMobileOpen(false)}
              className="absolute inset-0 bg-text-primary/30"
              aria-hidden="true"
            />
            <motion.aside
              role="dialog"
              aria-modal="true"
              aria-label="Navigation menu"
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ duration: DURATION.base, ease: EASE_OUT }}
              className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col bg-bg shadow-card-hover"
            >
              <div className="flex h-16 shrink-0 items-center justify-between px-5">
                <span className="text-sm font-bold uppercase tracking-[0.3em] text-text-primary">
                  Uni<span className="text-brand-text">HAP</span>
                </span>
                <button
                  type="button"
                  aria-label="Close navigation menu"
                  onClick={() => setMobileOpen(false)}
                  className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg text-text-muted transition-colors hover:bg-bg-subtle hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40"
                >
                  <X size={18} />
                </button>
              </div>
              <NavGroups pathname={pathname} onNavigate={() => setMobileOpen(false)} />
              <AccountBar />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>
    </>
  );
}
