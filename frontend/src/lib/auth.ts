import type { Role } from "@/lib/roles";

export const AUTH_STORAGE_KEY = "unihap.auth";

export type AuthState = Role | "guest";

export const GUEST: AuthState = "guest";

interface DemoCredential {
  email: string;
  password: string;
  role: Role;
}

// Fixed demo credential pairs for this evaluation build - checked entirely client-side.
// There is no backend user store or password hashing; this is a display-role selector,
// not real authentication. See the disclaimer surfaced in LoginModal/AccountStatus.
const DEMO_CREDENTIALS: DemoCredential[] = [
  { email: "test@gmail.com", password: "test@123", role: "normal" },
  { email: "admin.test@gmail.com", password: "test@123", role: "admin" },
];

export function parseAuthState(raw: string): AuthState {
  return raw === "admin" || raw === "normal" ? raw : GUEST;
}

export function findRoleForCredentials(email: string, password: string): Role | null {
  const match = DEMO_CREDENTIALS.find(
    (credential) => credential.email.toLowerCase() === email.trim().toLowerCase() && credential.password === password,
  );
  return match?.role ?? null;
}
