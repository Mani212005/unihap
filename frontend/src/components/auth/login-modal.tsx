"use client";

import { Eye, EyeOff, LogIn, Mail } from "lucide-react";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { useAuth } from "@/hooks/use-auth";
import { findRoleForCredentials } from "@/lib/auth";
import { cn } from "@/lib/utils";

export function LoginModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { login } = useAuth();
  const announce = useLiveAnnouncer();
  const router = useRouter();
  const emailId = useId();
  const passwordId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [showPassword, setShowPassword] = useState(false);

  function reset() {
    setEmail("");
    setPassword("");
    setError(null);
    setShowPassword(false);
  }

  function handleClose() {
    reset();
    onClose();
  }

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    const role = findRoleForCredentials(email, password);
    if (!role) {
      setError("Invalid email or password.");
      return;
    }
    login(role);
    announce(`Logged in as ${role === "admin" ? "Administrator" : "Normal User"}.`);
    reset();
    onClose();
    router.push("/catalog");
  }

  return (
    <Modal open={open} onClose={handleClose} title="Log in to UniHAP" size="lg">
      <div className="flex h-full flex-col items-center justify-center py-6">
        <div className="w-full max-w-sm rounded-2xl border border-border bg-bg-subtle/40 p-6 shadow-card">
          <div className="mb-6 flex flex-col items-center gap-2 text-center">
            <div className="flex h-11 w-11 items-center justify-center rounded-full bg-brand-bg text-brand-text">
              <LogIn size={20} />
            </div>
            <p className="text-sm text-text-faint">
              Demo login for this evaluation build - selects your view, not a real authenticated account.
            </p>
          </div>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor={emailId} className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                Email
              </label>
              <div className="relative">
                <Mail size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-text-faint" />
                <Input
                  id={emailId}
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  className="pl-10"
                />
              </div>
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor={passwordId} className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                Password
              </label>
              <div className="relative">
                <Input
                  id={passwordId}
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                  className="pr-11"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                  className={cn(
                    "absolute right-2.5 top-1/2 flex h-7 w-7 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-text-faint transition-colors",
                    "hover:bg-bg-subtle hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand/40",
                  )}
                >
                  {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            {error && (
              <p role="alert" className="rounded-lg bg-status-rejected-bg px-3 py-2 text-sm font-semibold text-status-rejected-text">
                {error}
              </p>
            )}
            <Button type="submit" variant="primary" className="mt-2 w-full">
              Log in
            </Button>
          </form>
        </div>
      </div>
    </Modal>
  );
}
