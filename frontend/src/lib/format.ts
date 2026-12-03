const solesFormat = new Intl.NumberFormat("es-PE", {
  style: "currency",
  currency: "PEN",
  maximumFractionDigits: 0,
});
const solesCentsFormat = new Intl.NumberFormat("es-PE", {
  style: "currency",
  currency: "PEN",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export const formatSoles = (amount: number) => solesFormat.format(amount);
export const formatSolesCents = (amount: number) => solesCentsFormat.format(amount);
export const formatPercent = (fraction: number, digits = 0) =>
  `${(fraction * 100).toFixed(digits)} %`;

export const MONTH_NAMES = [
  "enero",
  "febrero",
  "marzo",
  "abril",
  "mayo",
  "junio",
  "julio",
  "agosto",
  "setiembre",
  "octubre",
  "noviembre",
  "diciembre",
];
export const MONTH_SHORT = MONTH_NAMES.map((m) => m[0].toUpperCase() + m.slice(1, 3));

const parseMonth = (month: string) => {
  const [year, number] = month.split("-").map(Number);
  return { year, number };
};

export const monthOf = (month: string) => parseMonth(month).number;

export const formatMonth = (month: string) => {
  const { year, number } = parseMonth(month);
  return `${MONTH_SHORT[number - 1]} ${String(year).slice(2)}`;
};

export const formatMonthLong = (month: string) => {
  const { year, number } = parseMonth(month);
  return `${MONTH_NAMES[number - 1]} de ${year}`;
};

export const toMonth = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;

export const addMonths = (month: string, count: number) => {
  const { year, number } = parseMonth(month);
  return toMonth(new Date(year, number - 1 + count, 1));
};

export const formatDateLong = (date: Date) =>
  date.toLocaleDateString("es-PE", { day: "numeric", month: "long", year: "numeric" });

export const initials = (name: string) =>
  name
    .split(" ")
    .filter(Boolean)
    .map((part) => part[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
