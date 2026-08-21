"use client";

import { LogOut, ShieldCheck, User } from "lucide-react";
import { useRouter } from "next/navigation";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";

export function AccountStatus() {
  const { role, logout } = useAuth();
  const announce = useLiveAnnouncer();
  const router = useRouter();

  function handleLogout() {
    logout();
    announce("Logged out.");
    router.push("/");
  }

  const label = role === "admin" ? "Administrator" : "Normal User";
  const Icon = role === "admin" ? ShieldCheck : User;

  return (
    <div className="flex flex-col gap-3 p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">Account</p>
      <p className="-mt-2 text-sm text-text-faint">
        Demo login for this evaluation build - your role is fixed by which demo credentials you signed in with. This
        is not a real account or permission system.
      </p>
      <div className="flex items-center gap-2 rounded-lg border border-border bg-bg-subtle px-3.5 py-2.5 text-sm font-semibold text-text-primary">
        <Icon size={16} className="text-brand-text" />
        Logged in as {label}
      </div>
      <Button type="button" variant="outline" size="sm" className="self-start" onClick={handleLogout}>
        <LogOut size={14} />
        Log out
      </Button>
    </div>
  );
}
