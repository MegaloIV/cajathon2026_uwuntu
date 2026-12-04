import { ArrowRight, CalendarClock } from "lucide-react";
import type { ModuleId } from "@/components/shell/modules";
import { useAuth } from "@/features/auth/useAuth";
import { formatDateLong } from "@/lib/format";

type HomeHeaderProps = { onNavigate: (id: ModuleId) => void };

function weekday(date: Date) {
  const day = date.toLocaleDateString("es-PE", { weekday: "long" });
  return day[0].toUpperCase() + day.slice(1);
}

function greeting(date: Date) {
  const hour = date.getHours();
  return hour < 12 ? "Buenos días" : hour < 19 ? "Buenas tardes" : "Buenas noches";
}

/** Saludo con la fecha y los accesos directos a Evaluar y Reprogramar (gerente y asesor). */
export function HomeHeader({ onNavigate }: HomeHeaderProps) {
  const { user } = useAuth();
  const today = new Date();
  const firstName = user?.name.split(" ")[0];
  return (
    <div className="flex flex-col gap-5 px-1 pt-1 lg:flex-row lg:items-end lg:justify-between">
      <div>
        <p className="text-[14px] font-medium text-muted">
          {weekday(today)}, {formatDateLong(today)}
        </p>
        <h1 className="mt-1 font-display text-[30px] font-bold leading-tight tracking-[-0.025em] sm:text-[36px]">
          {greeting(today)}
          {firstName ? `, ${firstName}` : ""}
        </h1>
      </div>
      <div className="flex flex-wrap gap-2.5">
        <button
          type="button"
          onClick={() => onNavigate("restructuring")}
          className="pressable inline-flex h-12 items-center gap-2 rounded-full bg-white px-5 text-[14.5px] font-semibold shadow-[0_1px_2px_rgba(60,20,10,0.05)] hover:bg-surface-alt"
        >
          <CalendarClock size={17} className="text-muted" />
          Reprogramar
        </button>
        <button
          type="button"
          onClick={() => onNavigate("evaluation")}
          className="pressable group inline-flex h-12 items-center gap-3 rounded-full bg-brand pl-5 pr-1.5 text-[14.5px] font-semibold text-white hover:bg-brand-hover"
        >
          Evaluar a un cliente
          <span className="grid h-9 w-9 place-items-center rounded-full bg-white text-brand transition-transform duration-300 ease-[cubic-bezier(0.23,1,0.32,1)] group-hover:translate-x-0.5">
            <ArrowRight size={17} />
          </span>
        </button>
      </div>
    </div>
  );
}
