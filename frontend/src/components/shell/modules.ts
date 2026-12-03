import { Calculator, CalendarClock, type LucideIcon } from "lucide-react";

export type ModuleId = "evaluation" | "restructuring";

export const MODULES: { id: ModuleId; name: string; icon: LucideIcon }[] = [
  { id: "evaluation", name: "Evaluar", icon: Calculator },
  { id: "restructuring", name: "Reprogramar", icon: CalendarClock },
];
