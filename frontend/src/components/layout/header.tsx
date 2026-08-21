"use client";

import { ShieldCheck, User } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { LoginModal } from "@/components/auth/login-modal";
import { buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";
import { cn } from "@/lib/utils";

export function Header() {
  const { isLoggedIn, role } = useAuth();
  const [loginOpen, setLoginOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-bg/90 backdrop-blur-sm" style={{ boxShadow: "var(--shadow-navbar)" }}>
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5">
        <Link href="/" className="text-sm font-bold uppercase tracking-[0.3em] text-text-primary">
          Uni<span className="text-brand-text">HAP</span>
        </Link>
        <div className="flex items-center gap-3">
          <Link href="/catalog" className={cn(buttonVariants({ variant: "outline", size: "sm" }))}>
            Open Catalog
          </Link>
          {isLoggedIn ? (
            <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-text-muted">
              {role === "admin" ? <ShieldCheck size={14} className="text-brand-text" /> : <User size={14} className="text-brand-text" />}
              {role === "admin" ? "Administrator" : "Normal User"}
            </span>
          ) : (
            <button type="button" onClick={() => setLoginOpen(true)} className={cn(buttonVariants({ variant: "primary", size: "sm" }))}>
              Login
            </button>
          )}
        </div>
      </div>
      <LoginModal open={loginOpen} onClose={() => setLoginOpen(false)} />
    </header>
  );
}
