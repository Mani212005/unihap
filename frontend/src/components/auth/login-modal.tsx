"use client";

import { useId, useState } from "react";
import { useLiveAnnouncer } from "@/components/common/live-region";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { useAuth } from "@/hooks/use-auth";
import { findRoleForCredentials } from "@/lib/auth";

export function LoginModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { login } = useAuth();
  const announce = useLiveAnnouncer();
  const emailId = useId();
  const passwordId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reset() {
    setEmail("");
    setPassword("");
    setError(null);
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
  }

  return (
    <Modal open={open} onClose={handleClose} title="Log in to UniHAP" size="lg">
      <div className="flex h-full flex-col items-center justify-center py-6">
        <div className="w-full max-w-sm">
          <p className="mb-6 text-center text-sm text-text-faint">
            Demo login for this evaluation build - selects your view, not a real authenticated account.
          </p>
          <form onSubmit={handleSubmit} className="flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <label htmlFor={emailId} className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                Email
              </label>
              <Input
                id={emailId}
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor={passwordId} className="text-xs font-semibold uppercase tracking-wide text-text-muted">
                Password
              </label>
              <Input
                id={passwordId}
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            </div>
            {error && (
              <p role="alert" className="text-sm font-semibold text-status-rejected-text">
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
