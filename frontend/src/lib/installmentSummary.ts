import { MONTH_NAMES, formatMonthLong, formatSoles } from "./format";

type SummaryInstallment = { month: string; amount: number; interest_only?: boolean };

const monthRange = (first: string, last: string) => {
  if (first === last) return formatMonthLong(first);
  const [firstYear, firstNumber] = first.split("-").map(Number);
  const [lastYear, lastNumber] = last.split("-").map(Number);
  if (firstYear === lastYear)
    return `${MONTH_NAMES[firstNumber - 1]} a ${MONTH_NAMES[lastNumber - 1]} de ${lastYear}`;
  return `${formatMonthLong(first)} a ${formatMonthLong(last)}`;
};

const nextMonth = (month: string) => {
  const [year, number] = month.split("-").map(Number);
  return number === 12 ? `${year + 1}-01` : `${year}-${String(number + 1).padStart(2, "0")}`;
};

/** Lista de meses legible, juntando los seguidos: "enero a abril de 2027 y junio de 2027". */
export function formatMonthList(months: string[]): string {
  const ranges: { first: string; last: string }[] = [];
  for (const month of months) {
    const current = ranges.at(-1);
    if (current && nextMonth(current.last) === month) current.last = month;
    else ranges.push({ first: month, last: month });
  }
  const names = ranges.map(({ first, last }) => monthRange(first, last));
  if (names.length === 0) return "ninguno";
  return names.length > 1 ? `${names.slice(0, -1).join(", ")} y ${names.at(-1)}` : names[0];
}

/**
 * Resume las cuotas en líneas legibles para el cliente: junta los meses seguidos que pagan lo
 * mismo (redondeado al sol). Ej.: "enero a marzo de 2027: S/ 850 al mes (3 cuotas)".
 */
export function summarizeInstallments(installments: SummaryInstallment[]): string[] {
  const groups: {
    first: string;
    last: string;
    amount: number;
    interestOnly: boolean;
    count: number;
  }[] = [];
  for (const installment of installments) {
    const amount = Math.round(installment.amount);
    const interestOnly = Boolean(installment.interest_only);
    const current = groups.at(-1);
    if (current && current.amount === amount && current.interestOnly === interestOnly) {
      current.last = installment.month;
      current.count += 1;
    } else {
      groups.push({
        first: installment.month,
        last: installment.month,
        amount,
        interestOnly,
        count: 1,
      });
    }
  }
  return groups.map(({ first, last, amount, interestOnly, count }) => {
    const range = monthRange(first, last);
    if (amount === 0) return `${range}: no paga cuota (periodo de gracia)`;
    const each = count > 1 ? ` al mes (${count} cuotas)` : "";
    const note = interestOnly ? ", solo intereses" : "";
    return `${range}: ${formatSoles(amount)}${each}${note}`;
  });
}
