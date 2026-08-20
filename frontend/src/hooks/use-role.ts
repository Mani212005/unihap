"use client";

import { useLocalStorageValue } from "@/hooks/use-local-storage";
import { DEFAULT_ROLE, parseRole, ROLE_STORAGE_KEY, type Role } from "@/lib/roles";

export function useRole() {
  const [role, setRole] = useLocalStorageValue<Role>(ROLE_STORAGE_KEY, DEFAULT_ROLE, parseRole, (v) => v);
  return { role, setRole, isAdmin: role === "admin" };
}
