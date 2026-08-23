"use client";

import { LogIn, ShieldCheck, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { Modal } from "@/components/ui/modal";
import { useAuth } from "@/hooks/use-auth";
import type { Role } from "@/lib/roles";
import { cn } from "@/lib/utils";

export function LoginModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { login } = useAuth();
  const announce = useLiveAnnouncer();
  const router = useRouter();

  function handleLogin(role: Role) {
    login(role);
    announce(`Logged in as ${role === "admin" ? "Administrator" : "Normal User"}.`);
    onClose();
    router.push("/catalog");
  }

  return (
    <Modal open={open} onClose={onClose} title="Log in to UniHAP">
      <div className="flex h-full flex-col items-center justify-center py-6">
        <div className="w-full max-w-sm rounded-2xl border border-border bg-bg-subtle/40 p-6 shadow-card">
          <div className="mb-6 flex flex-col items-center gap-2 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-bg text-brand-text">
              <LogIn size={20} />
            </div>
            <p className="text-sm text-text-faint">
              Demo login for this evaluation build - pick a role to preview its view, not a real authenticated
              account.
            </p>
          </div>
          <div className="flex flex-col gap-3">
            <button
              type="button"
              onClick={() => handleLogin("normal")}
              className={cn(
                "flex items-center gap-3 rounded-xl border border-border bg-bg px-4 py-3.5 text-left transition-colors",
                "hover:border-brand hover:bg-brand-bg/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40",
              )}
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-bg-subtle text-text-muted">
                <User size={18} />
              </div>
              <div className="flex flex-col">
                <span className="text-sm font-semibold text-text-primary">Log in as Employee</span>
                <span className="text-xs text-text-faint">Standard catalog and review access.</span>
              </div>
            </button>
            <button
              type="button"
              onClick={() => handleLogin("admin")}
              className={cn(
                "flex items-center gap-3 rounded-xl border border-border bg-bg px-4 py-3.5 text-left transition-colors",
                "hover:border-brand hover:bg-brand-bg/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40",
              )}
            >
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-bg-subtle text-text-muted">
                <ShieldCheck size={18} />
              </div>
              <div className="flex flex-col">
                <span className="text-sm font-semibold text-text-primary">Log in as Admin</span>
                <span className="text-xs text-text-faint">Adds Taxonomy, Knowledge Graph, and Benchmark.</span>
              </div>
            </button>
          </div>
        </div>
      </div>
    </Modal>
  );
}
