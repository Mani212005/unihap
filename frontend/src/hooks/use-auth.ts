"use client";

import { useCallback } from "react";
import { useLocalStorageValue } from "@/hooks/use-local-storage";
import { AUTH_STORAGE_KEY, GUEST, parseAuthState, type AuthState } from "@/lib/auth";
import type { Role } from "@/lib/roles";

export function useAuth() {
  const [authState, setAuthState] = useLocalStorageValue<AuthState>(AUTH_STORAGE_KEY, GUEST, parseAuthState, (v) => v);

  const isLoggedIn = authState !== GUEST;
  const login = useCallback((role: Role) => setAuthState(role), [setAuthState]);
  const logout = useCallback(() => setAuthState(GUEST), [setAuthState]);

  return {
    isLoggedIn,
    role: isLoggedIn ? (authState as Role) : null,
    login,
    logout,
  };
}
