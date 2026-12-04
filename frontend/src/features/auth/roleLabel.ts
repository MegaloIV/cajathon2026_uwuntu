import type { Role } from "./authContext";

export const ROLE_LABEL: Record<Role, string> = {
  analista: "Asesor de negocios",
  supervisor: "Supervisor",
  gerente_negocios: "Gerente de negocios",
  gerente_regional: "Gerente regional",
};

export const isManager = (role: Role | undefined) =>
  role === "supervisor" || role === "gerente_negocios" || role === "gerente_regional";
