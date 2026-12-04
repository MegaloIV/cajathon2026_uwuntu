import { MapPin } from "lucide-react";
import { useAuth } from "./useAuth";

/** Aviso discreto para el gerente regional: la API le muestra solo su región. */
export function RegionNotice() {
  const { user } = useAuth();
  if (!user?.region) return null;
  return (
    <p
      role="status"
      className="mb-4 inline-flex items-center gap-2 rounded-full bg-sunken px-4 py-2 text-[12.5px] font-medium text-muted"
    >
      <MapPin size={14} className="shrink-0" />
      Viendo solo {user.region}
    </p>
  );
}
