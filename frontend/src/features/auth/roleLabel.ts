import type { Role } from "./authContext";

export const ROLE_LABEL: Record<Role, string> = {
  asesor: "Asesor de negocios",
  gerente: "Gerente",
};

// Nombres anteriores a la migración 20261204000007_roles_asesor_gerente de Supabase:
// una base que todavía no la tiene sigue funcionando, con el rol equivalente.
const LEGACY_ROLE: Record<string, Role> = {
  analista: "asesor",
  supervisor: "gerente",
  gerente_negocios: "gerente",
  gerente_regional: "gerente",
};

/** Rol leído de `perfiles.rol`; si falta o no se conoce, el de menos permisos. */
export function toRole(value: string | null | undefined): Role {
  if (value === "asesor" || value === "gerente") return value;
  return (value && LEGACY_ROLE[value]) || "asesor";
}

export const isManager = (role: Role | undefined) => role === "gerente";
