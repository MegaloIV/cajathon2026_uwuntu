import { useContext } from "react";
import { EnfenContext } from "./enfenContext";

/** Estado ENFEN vigente, compartido por toda la app (una sola petición). */
export function useEnfen() {
  const context = useContext(EnfenContext);
  if (!context) throw new Error("useEnfen debe usarse dentro de EnfenProvider");
  return context;
}
