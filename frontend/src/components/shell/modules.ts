import {
  Calculator,
  CalendarClock,
  CalendarRange,
  LayoutDashboard,
  MapPinned,
  PieChart,
  type LucideIcon,
} from "lucide-react";

export type ModuleId =
  "home" | "evaluation" | "restructuring" | "planning" | "portfolio" | "exposure";

export type ModuleInfo = { id: ModuleId; name: string; icon: LucideIcon; managerOnly?: boolean };

export const MODULES: ModuleInfo[] = [
  { id: "home", name: "Inicio", icon: LayoutDashboard },
  { id: "evaluation", name: "Evaluar", icon: Calculator },
  { id: "restructuring", name: "Reprogramar", icon: CalendarClock },
  { id: "planning", name: "Planificar", icon: CalendarRange, managerOnly: true },
  { id: "portfolio", name: "Cartera", icon: PieChart, managerOnly: true },
  { id: "exposure", name: "Exposición", icon: MapPinned, managerOnly: true },
];
