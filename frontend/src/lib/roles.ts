export type Role = "normal" | "admin";

export const ROLE_STORAGE_KEY = "unihap.role";

export const DEFAULT_ROLE: Role = "normal";

export function parseRole(raw: string): Role {
  return raw === "admin" ? "admin" : "normal";
}
