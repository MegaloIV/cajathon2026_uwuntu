/**
 * Datos de prueba ficticios para llenar los formularios en pruebas y demos.
 *
 * Cada llamada devuelve valores distintos, realistas para un microcrédito de una caja municipal
 * y que pasan las validaciones de los formularios. Nada viene de clientes reales: no hay
 * nombres, DNI ni RUC.
 */
import type { SbsRating } from "@/api/types";

/** El botón de datos de prueba se ve salvo que `VITE_DEMO_FILL` sea "false". */
export const DEMO_FILL_ENABLED = import.meta.env.VITE_DEMO_FILL !== "false";

// --- Azar ------------------------------------------------------------------------------------

const between = (min: number, max: number) => min + Math.random() * (max - min);
const randInt = (min: number, max: number) => Math.floor(between(min, max + 1));
const chance = (probability: number) => Math.random() < probability;
const roundTo = (value: number, step: number) => Math.round(value / step) * step;
const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));
/** Monto entre `min` y `max`, redondeado a `step` (50, 100, 500…). */
const amountIn = (min: number, max: number, step: number) =>
  clamp(
    roundTo(between(min, max), step),
    Math.ceil(min / step) * step,
    Math.floor(max / step) * step,
  );

export const pick = <T>(items: readonly T[]): T => items[Math.floor(Math.random() * items.length)];

/** Elige según pesos: `[[valor, peso], …]`. */
const weighted = <T>(options: readonly (readonly [T, number])[]): T => {
  let roll = Math.random() * options.reduce((sum, [, weight]) => sum + weight, 0);
  for (const [value, weight] of options) {
    roll -= weight;
    if (roll < 0) return value;
  }
  return options[options.length - 1][0];
};

/** Algunos elementos al azar (cada uno con probabilidad `p`), al menos `min`. */
const pickSome = <T>(items: readonly T[], p: number, min: number): T[] => {
  const chosen = items.filter(() => chance(p));
  const rest = items.filter((item) => !chosen.includes(item));
  while (chosen.length < Math.min(min, items.length)) {
    const extra = rest.splice(Math.floor(Math.random() * rest.length), 1)[0];
    chosen.push(extra);
  }
  return chosen;
};

/** Un id del catálogo, distinto del actual si se puede (para que cada clic cambie algo). */
export const pickOtherId = (items: readonly { id: string }[], current: string): string => {
  if (items.length === 0) return current;
  const others = items.filter((item) => item.id !== current);
  return pick(others.length > 0 ? others : items).id;
};

/** Mes del año (1-12) desplazado `offset` meses, dando la vuelta al año. */
const wrapMonth = (month: number, offset: number) => ((((month - 1 + offset) % 12) + 12) % 12) + 1;
const block = (start: number, length: number) =>
  Array.from({ length }, (_, i) => wrapMonth(start, i));

// --- Temporada por giro ----------------------------------------------------------------------

export type DemoMonthKind = "normal" | "strong" | "weak" | "none";

type SeasonPattern =
  | { kind: "campaign"; strong: number[]; weak: number[] }
  /** Ciclo productivo: meses sin ingreso (siembra → cosecha) y la cosecha justo después. */
  | { kind: "crop"; starts: number[]; length: [number, number] }
  /** Pesca: buena temporada, meses flojos y, a veces, veda sin ingreso. */
  | { kind: "closed_season"; strong: number[]; weak: number[]; closed: number[] };

const SCHOOL = [1, 2, 3];
const DRY_SEASON = [5, 6, 7, 8, 9, 10];
const RAINY = [1, 2, 3];

/** Temporadas plausibles por giro del catálogo (id). Los que faltan usan el de su sector. */
const SEASON_BY_TYPE: Record<string, SeasonPattern> = {
  footwear: { kind: "campaign", strong: [...SCHOOL, 12], weak: [5, 6, 8, 9] },
  leather: { kind: "campaign", strong: [10, 11, 12, 1], weak: [4, 5, 6] },
  bakery: { kind: "campaign", strong: [12, 7, 5], weak: [2, 3, 8] },
  apparel: { kind: "campaign", strong: [12, 7, 2, 3], weak: [5, 6, 9] },
  furniture: { kind: "campaign", strong: [11, 12, 7], weak: RAINY },
  printing: { kind: "campaign", strong: [...SCHOOL, 12], weak: [6, 7, 8] },
  metalworking: { kind: "campaign", strong: DRY_SEASON, weak: RAINY },
  food_processing: { kind: "campaign", strong: [5, 6, 7], weak: RAINY },
  agroexport: { kind: "campaign", strong: [9, 10, 11, 12], weak: [2, 3, 4] },
  agriculture: { kind: "crop", starts: [12, 1, 2, 8, 9, 10], length: [3, 5] },
  livestock: { kind: "campaign", strong: [12, 7], weak: [2, 3, 9] },
  fishing: { kind: "closed_season", strong: [5, 6, 7, 8], weak: RAINY, closed: [2, 3, 4] },
  mining: { kind: "campaign", strong: [6, 7, 8], weak: RAINY },
  hardware_store: { kind: "campaign", strong: DRY_SEASON, weak: RAINY },
  construction: { kind: "campaign", strong: DRY_SEASON, weak: RAINY },
  transport: { kind: "campaign", strong: [12, 7, 1], weak: [2, 3] },
  lodging_tourism: { kind: "campaign", strong: [1, 2, 7, 9, 10], weak: [5, 6, 11] },
  restaurant: { kind: "campaign", strong: [12, 7, 5], weak: [2, 3] },
  health: { kind: "campaign", strong: [6, 7], weak: [1, 2] },
  education: { kind: "campaign", strong: [3, 4], weak: [1, 2, 12] },
  automotive: { kind: "campaign", strong: [12, 7, 3], weak: [1, 2] },
  professional_services: { kind: "campaign", strong: [3, 4, 12], weak: [1, 2] },
  personal_services: { kind: "campaign", strong: [12, 5, 7], weak: [1, 2, 8] },
  grocery: { kind: "campaign", strong: [12, 7], weak: [2, 3, 8] },
  general_trade: { kind: "campaign", strong: [12, 7, 5], weak: [1, 2, 8] },
  manufacturing_other: { kind: "campaign", strong: [10, 11, 12], weak: [1, 2] },
  other_business: { kind: "campaign", strong: [12, 7], weak: [1, 2] },
};

const SEASON_BY_SECTOR: Record<string, string> = {
  agriculture: "agriculture",
  agroexport: "agroexport",
  apparel: "apparel",
  bakery: "bakery",
  construction: "construction",
  fishing: "fishing",
  footwear: "footwear",
  furniture: "furniture",
  livestock: "livestock",
  manufacturing: "manufacturing_other",
  metalworking: "metalworking",
  printing: "printing",
  retail: "general_trade",
  services: "restaurant",
  tourism: "lodging_tourism",
};

const patternFor = (businessId: string, sector?: string): SeasonPattern =>
  SEASON_BY_TYPE[businessId] ??
  SEASON_BY_TYPE[SEASON_BY_SECTOR[sector ?? ""] ?? ""] ??
  SEASON_BY_TYPE.general_trade;

/**
 * Temporada de 12 meses (enero primero) plausible para el giro: campañas (escolar, Navidad,
 * Fiestas Patrias, Día de la Madre), lluvias o, en el agro, meses sin ingreso hasta la cosecha.
 * Siempre queda al menos un mes con ingreso.
 */
export function randomSeason(businessId: string, sector?: string): DemoMonthKind[] {
  const season: DemoMonthKind[] = Array.from({ length: 12 }, () => "normal");
  const set = (months: number[], kind: DemoMonthKind) =>
    months.forEach((m) => (season[m - 1] = kind));
  const pattern = patternFor(businessId, sector);

  if (pattern.kind === "crop") {
    const start = pick(pattern.starts);
    const length = randInt(...pattern.length);
    set(block(start, length), "none");
    set(block(wrapMonth(start, length), randInt(1, 2)), "strong"); // cosecha
    if (chance(0.5)) set([wrapMonth(start, -1)], "weak"); // preparación del terreno
    return season;
  }

  set(pickSome(pattern.weak, 0.65, 1), "weak");
  if (pattern.kind === "closed_season" && chance(0.45)) {
    const start = pick(pattern.closed);
    set(block(start, randInt(1, 2)), "none");
  }
  // Un mes flojo extra de vez en cuando, para que no salga siempre igual.
  if (chance(0.3)) {
    const free = season.flatMap((kind, i) => (kind === "normal" ? [i + 1] : []));
    if (free.length > 0) set([pick(free)], "weak");
  }
  set(pickSome(pattern.strong, 0.7, 1), "strong");
  return season;
}

// --- Flujo de caja ---------------------------------------------------------------------------

/** Escala de ventas mensuales por giro frente a un comercio típico (1 = S/ 2,500–14,000). */
const INCOME_SCALE: Record<string, number> = {
  agriculture: 0.85,
  agroexport: 1.6,
  construction: 1.5,
  education: 1.1,
  fishing: 0.9,
  food_processing: 1.6,
  hardware_store: 1.6,
  leather: 1.2,
  lodging_tourism: 1.2,
  mining: 1.5,
  personal_services: 0.7,
  professional_services: 0.8,
  transport: 1.2,
};

export type DemoCashFlow = {
  income: number;
  expenses: number;
  householdIncome: number;
  debtPayments: number;
};

/**
 * Flujo de un mes típico. Casi siempre los gastos quedan holgados frente a las ventas, pero a
 * veces quedan ajustados o muy ajustados (para ver la alerta en ámbar o en rojo). El saldo neto
 * nunca queda negativo.
 */
export function randomCashFlow({
  businessId = "",
  scale = 1,
}: { businessId?: string; scale?: number } = {}): DemoCashFlow {
  const factor = (INCOME_SCALE[businessId] ?? 1) * scale;
  const income = amountIn(2500 * factor, 14000 * factor, 100);
  const expenseShare = weighted([
    [between(0.42, 0.68), 65],
    [between(0.72, 0.84), 25],
    [between(0.86, 0.93), 10],
  ]);
  const expenses = roundTo(income * expenseShare, 50);
  const householdIncome = chance(0.45) ? amountIn(400, 2500, 50) : 0;
  const maxDebt = Math.floor((income + householdIncome - expenses - income * 0.04) / 50) * 50;
  const debtPayments = chance(0.6)
    ? Math.max(0, Math.min(amountIn(150, Math.max(200, income * 0.12), 50), maxDebt))
    : 0;
  return { income, expenses, householdIncome, debtPayments };
}

// --- Centrales de riesgo ---------------------------------------------------------------------

export type DemoCreditBureau = { rating: SbsRating | ""; overdue: boolean };

/** Calificación SBS: casi siempre normal; a veces sin registrar, CPP o peor. */
export function randomCreditBureau(): DemoCreditBureau {
  const rating = weighted<SbsRating | "">([
    ["normal", 62],
    ["", 14],
    ["cpp", 13],
    ["deficient", 6],
    ["doubtful", 3],
    ["loss", 2],
  ]);
  const overdueOdds = rating === "" ? 0 : rating === "normal" ? 0.05 : rating === "cpp" ? 0.3 : 0.6;
  return { rating, overdue: chance(overdueOdds) };
}

// --- Eventos esperados -----------------------------------------------------------------------

export type DemoEvent = {
  id: number;
  description: string;
  startMonth: string;
  durationMonths: number;
  dropPercent: number;
};

const EVENTS: { description: string; drop: [number, number]; months: [number, number] }[] = [
  { description: "Obra de la pista frente al negocio", drop: [20, 45], months: [2, 4] },
  { description: "Embarazo en el hogar: atenderá menos horas", drop: [20, 40], months: [2, 4] },
  { description: "Remodelación del local: cerrará unas semanas", drop: [40, 70], months: [1, 2] },
  { description: "Mudanza del puesto a otro pabellón del mercado", drop: [15, 35], months: [1, 2] },
  { description: "Operación de un familiar: atenderá menos días", drop: [15, 35], months: [1, 2] },
  { description: "Abrió un negocio igual a la vuelta", drop: [10, 25], months: [3, 6] },
  {
    description: "Cambio de proveedor principal: menos mercadería",
    drop: [10, 25],
    months: [1, 3],
  },
  { description: "Viaje a Lima por la salud de un familiar", drop: [30, 60], months: [1, 1] },
  { description: "Corte de agua prolongado en la zona", drop: [15, 30], months: [1, 1] },
  { description: "Venta del vehículo de reparto", drop: [15, 30], months: [2, 3] },
];

/** De 1 a 2 eventos que bajan el ingreso, dentro de los meses del plazo (`months`). */
export function randomEvents(months: readonly string[]): DemoEvent[] {
  if (months.length === 0) return [];
  const count = chance(0.7) ? 1 : 2;
  const candidates = months.slice(0, Math.max(1, months.length - 1));
  return pickSome(EVENTS, 0, count).map((event, i) => ({
    id: i + 1,
    description: event.description,
    startMonth: pick(candidates),
    durationMonths: randInt(...event.months),
    dropPercent: amountIn(event.drop[0], event.drop[1], 5),
  }));
}

// --- Crédito ---------------------------------------------------------------------------------

const MIN_AMOUNT = 2000;
const MAX_AMOUNT = 40000;
const TERMS = [6, 9, 12, 12, 15, 18, 18, 24, 24, 30, 36];

const randomRate = () => roundTo(between(25, 55), 0.5);
const monthlyRate = (ratePercent: number) => (1 + ratePercent / 100) ** (1 / 12) - 1;
/** Monto que se paga con una cuota fija `installment` en `term` meses (anualidad). */
const principalFor = (installment: number, ratePercent: number, term: number) => {
  const i = monthlyRate(ratePercent);
  return (installment * (1 - (1 + i) ** -term)) / i;
};
const roundAmount = (amount: number) => {
  const value = clamp(amount, MIN_AMOUNT, MAX_AMOUNT);
  return clamp(roundTo(value, value >= 10000 ? 500 : 100), MIN_AMOUNT, MAX_AMOUNT);
};

export type DemoLoan = {
  amount: number;
  termMonths: number;
  ratePercent: number;
  startMonth: string;
};

/**
 * Monto, plazo y TEA de un microcrédito (S/ 2,000–40,000; 6–36 meses; TEA 25–55 %). La cuota
 * sale del saldo neto del flujo: casi siempre cómoda, a veces ajustada o por encima de lo que
 * puede pagar. La primera cuota cae en uno de los próximos meses válidos.
 */
export function randomLoan(netBalance: number, startOptions: readonly string[]): DemoLoan {
  return { ...randomLoanTerms(netBalance), startMonth: pick(startOptions.slice(0, 4)) };
}

/** Solo monto, plazo y TEA (ver `randomLoan`). */
export function randomLoanTerms(netBalance: number): Omit<DemoLoan, "startMonth"> {
  const ratePercent = randomRate();
  const termMonths = pick(TERMS);
  const share = weighted([
    [between(0.25, 0.55), 60],
    [between(0.6, 0.9), 25],
    [between(0.95, 1.35), 15],
  ]);
  const installment = Math.max(150, netBalance) * share;
  return {
    amount: roundAmount(principalFor(installment, ratePercent, termMonths)),
    termMonths,
    ratePercent,
  };
}

// --- Reprogramación --------------------------------------------------------------------------

/** Meses sin ingreso del negocio: a menudo ninguno, a veces un ciclo de cultivo o lluvias. */
export function randomNoIncomeMonths(): number[] {
  const months = weighted<() => number[]>([
    [() => [], 45],
    [() => block(pick([12, 1, 2, 9, 10]), randInt(2, 4)), 40],
    [() => pickSome(RAINY, 0.4, 1), 15],
  ])();
  return [...new Set(months)].sort((a, b) => a - b);
}

export type DemoGrace = "0" | "1" | "2" | "3";

export type DemoRestructuringLoan = {
  principal: number;
  totalDebt: number;
  ratePercent: number;
  term: number;
  grace: DemoGrace;
  graceKind: "full" | "partial";
  startMonth: string;
};

/** Crédito vigente y condiciones: la deuda total siempre es mayor o igual que el saldo. */
export function randomRestructuringLoan(
  income: number,
  startOptions: readonly string[],
): DemoRestructuringLoan {
  const principal = roundAmount(Math.max(income, 1500) * between(0.8, 5));
  const arrears = Math.ceil((principal * between(0.02, 0.25)) / 50) * 50;
  return {
    principal,
    totalDebt: principal + arrears,
    ratePercent: randomRate(),
    term: pick([12, 18, 24, 24, 30, 36]),
    grace: weighted<DemoGrace>([
      ["0", 25],
      ["1", 25],
      ["2", 30],
      ["3", 20],
    ]),
    graceKind: chance(0.65) ? "partial" : "full",
    startMonth: pick(startOptions.slice(0, 4)),
  };
}

// --- Planificación ---------------------------------------------------------------------------

/** Meta base mensual de colocación de una zona (S/ 25,000–180,000, redondeada a 500). */
export const randomLendingBase = () => amountIn(25000, 180000, 500);
