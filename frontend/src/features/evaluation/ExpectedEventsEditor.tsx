import { Plus, X } from "lucide-react";
import { FillDemoButton } from "@/components/ui/FillDemoButton";
import { NumberField } from "@/components/ui/NumberField";
import { SelectField } from "@/components/ui/SelectField";
import { randomEvents } from "@/lib/demoData";
import { formatMonthLong } from "@/lib/format";
import type { EventDraft } from "./advisorInputs";

const MAX_EVENTS = 10;
const MAX_DESCRIPTION = 80;

type ExpectedEventsEditorProps = {
  events: EventDraft[];
  onChange: (events: EventDraft[]) => void;
  months: string[]; // meses que se pueden elegir (los del plazo)
};

/** Eventos que bajarán el ingreso en meses concretos (la parte cualitativa del experto). */
export function ExpectedEventsEditor({ events, onChange, months }: ExpectedEventsEditorProps) {
  const update = (id: number, patch: Partial<EventDraft>) =>
    onChange(events.map((e) => (e.id === id ? { ...e, ...patch } : e)));
  const add = () =>
    onChange([
      ...events,
      {
        id: Math.max(0, ...events.map((e) => e.id)) + 1,
        description: "",
        startMonth: months[0],
        durationMonths: 1,
        dropPercent: 30,
      },
    ]);

  return (
    <div className="mt-6">
      <div className="mb-3 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[13.5px] font-semibold">Eventos que afectarán el negocio</p>
          <p className="text-[12.5px] text-muted">
            Lo que los números todavía no muestran: un embarazo, una obra frente al negocio. Baja el
            ingreso de esos meses antes de calcular. La descripción no sale de la Caja: al sustento
            solo va la cifra.
          </p>
        </div>
        <FillDemoButton onFill={() => onChange(randomEvents(months))} />
      </div>
      <div className="space-y-3">
        {events.map((e) => {
          const options = months.includes(e.startMonth) ? months : [e.startMonth, ...months];
          return (
            <div key={e.id} className="rounded-[24px] border border-sep p-4">
              <div className="flex items-end gap-3">
                <label className="block min-w-0 flex-1">
                  <span className="mb-1.5 block text-[13px] font-semibold">Qué pasará</span>
                  <span className="flex h-12 items-center rounded-full bg-sunken px-5 ring-brand transition-shadow focus-within:ring-2">
                    <input
                      value={e.description}
                      maxLength={MAX_DESCRIPTION}
                      placeholder="Por ejemplo, obra de la pista frente al taller"
                      onChange={(ev) => update(e.id, { description: ev.target.value })}
                      className="w-full min-w-0 bg-transparent text-[15px] font-semibold outline-none placeholder:font-normal placeholder:text-faint"
                    />
                  </span>
                </label>
                <button
                  type="button"
                  onClick={() => onChange(events.filter((x) => x.id !== e.id))}
                  aria-label="Quitar el evento"
                  className="pressable grid h-12 w-12 shrink-0 place-items-center rounded-full bg-sunken text-muted hover:text-ink"
                >
                  <X size={17} />
                </button>
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-3">
                <SelectField
                  label="Desde"
                  value={e.startMonth}
                  onChange={(startMonth) => update(e.id, { startMonth })}
                >
                  {options.map((m) => (
                    <option key={m} value={m}>
                      {formatMonthLong(m)}
                    </option>
                  ))}
                </SelectField>
                <NumberField
                  label="Durante"
                  value={e.durationMonths}
                  onChange={(durationMonths) => update(e.id, { durationMonths })}
                  suffix="meses"
                  min={1}
                  max={60}
                />
                <NumberField
                  label="El ingreso baja"
                  value={e.dropPercent}
                  onChange={(dropPercent) => update(e.id, { dropPercent })}
                  suffix="%"
                  min={1}
                  max={100}
                />
              </div>
            </div>
          );
        })}
      </div>
      {events.length < MAX_EVENTS && (
        <button
          type="button"
          onClick={add}
          className="pressable mt-3 inline-flex items-center gap-2 rounded-full bg-sunken py-2 pl-2 pr-4 text-[13.5px] font-semibold text-muted hover:text-ink"
        >
          <span className="grid h-7 w-7 place-items-center rounded-full bg-white">
            <Plus size={15} />
          </span>
          Agregar un evento
        </button>
      )}
    </div>
  );
}
