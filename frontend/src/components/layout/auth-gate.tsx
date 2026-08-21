"use client";

import { Lock } from "lucide-react";
import { useState } from "react";
import { LoginModal } from "@/components/auth/login-modal";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/hooks/use-auth";

export function AuthGate({ children }: { children: React.ReactNode }) {
  const { isLoggedIn } = useAuth();
  const [modalOpen, setModalOpen] = useState(true);

  if (isLoggedIn) return <>{children}</>;

  return (
    <div className="flex min-h-screen flex-1 flex-col items-center justify-center gap-4 bg-bg px-6 text-center">
      <div className="flex h-12 w-12 items-center justify-center rounded-full bg-brand-bg text-brand-text">
        <Lock size={20} />
      </div>
      <h1 className="text-lg font-bold text-text-primary">Log in to continue</h1>
      <p className="max-w-sm text-sm text-text-muted">
        This page requires a demo login. Log in to select your view before continuing.
      </p>
      <Button type="button" variant="primary" onClick={() => setModalOpen(true)}>
        Log in
      </Button>
      <LoginModal open={modalOpen} onClose={() => setModalOpen(false)} />
    </div>
  );
}
