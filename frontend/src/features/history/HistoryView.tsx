import { useState } from "react";
import { EvaluationDetailView } from "./EvaluationDetailView";
import { EvaluationList, type HistoryFilters } from "./EvaluationList";
import { evaluationFromUrl, setEvaluationInUrl } from "./evaluationUrl";

/** Historial de evaluaciones: la lista con filtros y, al abrir una, su resultado guardado. */
export function HistoryView() {
  const [selected, setSelected] = useState<string | null>(evaluationFromUrl);
  const [filters, setFilters] = useState<HistoryFilters>({
    zone: "",
    businessType: "",
    advisor: "",
  });

  const select = (id: string | null) => {
    setSelected(id);
    setEvaluationInUrl(id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  return selected ? (
    <EvaluationDetailView key={selected} evaluationId={selected} onBack={() => select(null)} />
  ) : (
    <EvaluationList filters={filters} onFiltersChange={setFilters} onOpen={select} />
  );
}
