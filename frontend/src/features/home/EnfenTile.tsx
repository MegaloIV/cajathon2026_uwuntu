import { Radar } from "lucide-react";
import type { EnfenStatus } from "@/api/types";
import { KpiTile } from "./KpiTile";
import { ENFEN_LABEL, MAGNITUDE_LABEL } from "./labels";

type EnfenTileProps = { enfen: EnfenStatus | null; loading: boolean };

/** Estado del aviso ENFEN vigente; se resalta con la alerta oficial. */
export function EnfenTile({ enfen, loading }: EnfenTileProps) {
  const status = enfen?.status ?? null;
  const magnitude = enfen?.expected_magnitude;
  return (
    <KpiTile
      icon={Radar}
      label="Aviso ENFEN"
      accent={status === "alert"}
      loading={loading}
      value={status ? ENFEN_LABEL[status] : "—"}
      detail={
        enfen && (
          <>
            {magnitude ? `Magnitud ${MAGNITUDE_LABEL[magnitude]} · ` : ""}
            comunicado del{" "}
            {new Date(`${enfen.issued_on}T00:00:00`).toLocaleDateString("es-PE", {
              day: "numeric",
              month: "long",
            })}
          </>
        )
      }
    />
  );
}
