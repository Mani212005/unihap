"use client";

import { useAuth } from "@/hooks/use-auth";
import { DEFAULT_ROLE, type Role } from "@/lib/roles";

export function useRole() {
  const { role: authRole } = useAuth();
  const role: Role = authRole ?? DEFAULT_ROLE;
  return { role, isAdmin: role === "admin" };
}
