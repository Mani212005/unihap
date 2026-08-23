import type { Role } from "@/lib/roles";

export const AUTH_STORAGE_KEY = "unihap.auth";

export type AuthState = Role | "guest";

export const GUEST: AuthState = "guest";

export function parseAuthState(raw: string): AuthState {
  return raw === "admin" || raw === "normal" ? raw : GUEST;
}
