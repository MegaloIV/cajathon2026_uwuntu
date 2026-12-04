/**
 * Conversación de visita ficticia para probar "Completar con la conversación de la visita".
 *
 * Arma un relato del asesor en español peruano, coherente con el giro elegido (temporada,
 * gastos y destino del préstamo), con cifras distintas en cada llamada. Nunca lleva nombres,
 * DNI ni RUC.
 */
import { MONTH_NAMES } from "./format";
import {
  pick,
  randomCashFlow,
  randomLoanTerms,
  randomSeason,
  type DemoMonthKind,
} from "./demoData";

type Business = { id: string; name: string; sector?: string };

const OPENING: Record<string, string[]> = {
  footwear: [
    "Tiene un taller de calzado en su casa; hace zapatos escolares y de dama con dos operarios.",
    "Fabrica sandalias y zapatos de vestir por docenas y los deja a las tiendas del centro.",
  ],
  leather: ["Vende cuero, suelas y pegamento a los talleres de calzado del barrio."],
  bakery: [
    "Tiene una panadería de barrio; hornea dos veces al día y también vende tortas por encargo.",
    "Su panadería vende pan francés y de yema por las mañanas, y pasteles en la tarde.",
  ],
  apparel: [
    "Confecciona buzos y polos con tres máquinas; vende en el mercado y a colegios de la zona.",
    "Tiene un taller de costura: hace uniformes escolares y ropa de trabajo a pedido.",
  ],
  furniture: ["Tiene una carpintería: hace roperos, camas y cocinas a medida."],
  printing: ["Tiene una imprenta pequeña: tarjetas, volantes, agendas y trabajos para colegios."],
  metalworking: ["Tiene un taller de soldadura: puertas, rejas y estructuras para techos."],
  food_processing: ["Tiene un molino pequeño; pila arroz para los agricultores de la zona."],
  agroexport: [
    "Siembra espárrago en cuatro hectáreas y le vende a una agroexportadora con contrato por campaña.",
    "Produce arándano y palta para acopiadores que exportan; tiene riego por goteo.",
  ],
  agriculture: [
    "Siembra arroz en dos hectáreas alquiladas y algo de maíz para la casa.",
    "Tiene tres hectáreas de maíz amarillo duro; vende la cosecha a un acopiador.",
    "Cultiva caña y menestras en su chacra, con agua de riego por turnos.",
  ],
  livestock: ["Cría pollos de engorde y algunos cuyes; vende en el mercado mayorista."],
  fishing: ["Es pescador artesanal: sale en su bote con dos ayudantes y vende en el muelle."],
  mining: ["Alquila herramientas y hace fletes de material para una contratista minera."],
  hardware_store: [
    "Tiene una ferretería con venta de cemento, fierro y materiales de construcción.",
  ],
  construction: ["Hace obras de albañilería y acabados con una cuadrilla de cuatro personas."],
  transport: ["Tiene una camioneta de carga y hace fletes a los mercados y a la sierra."],
  lodging_tourism: ["Tiene un hospedaje de ocho habitaciones cerca de la playa."],
  restaurant: [
    "Tiene un restaurante de menú y los fines de semana vende ceviche y platos a la carta.",
    "Vende desayunos y almuerzos en un local cerca del mercado.",
  ],
  health: ["Tiene una botica en una avenida transitada, con un técnico en farmacia."],
  education: ["Tiene un nido y una academia de reforzamiento con unos cuarenta alumnos."],
  automotive: ["Tiene un taller de mecánica y vende repuestos para mototaxis."],
  professional_services: ["Lleva la contabilidad de bodegas y pequeños negocios del barrio."],
  personal_services: ["Tiene un salón de belleza y también decora fiestas y eventos."],
  grocery: [
    "Tiene una bodega en la sala de su casa; atiende de siete de la mañana a diez de la noche.",
    "Su minimarket vende abarrotes, gaseosas y productos de limpieza.",
  ],
  general_trade: ["Tiene un puesto de ropa y bazar en el mercado."],
  other_business: ["Tiene un pequeño negocio en su casa que atiende con su familia."],
  manufacturing_other: [
    "Fabrica productos de limpieza en un taller pequeño y los reparte a bodegas.",
  ],
};

const PURPOSE: Record<string, string[]> = {
  agriculture: ["comprar semilla, urea y pagar jornales de la próxima campaña"],
  agroexport: ["ampliar el riego tecnificado y pagar la mano de obra de la cosecha"],
  footwear: ["comprar cuero y suelas antes de la campaña escolar"],
  bakery: ["comprar un horno más grande y harina por volumen"],
  apparel: ["comprar tela por rollos y una máquina remalladora"],
  fishing: ["cambiar el motor del bote y comprar redes"],
  transport: ["reparar el motor de la camioneta y cambiar llantas"],
  construction: ["comprar una mezcladora y herramientas"],
  lodging_tourism: ["equipar dos habitaciones más antes del verano"],
  restaurant: ["comprar una cocina industrial y mesas"],
};

const GENERIC_PURPOSE = [
  "capital de trabajo: surtir mercadería antes de la temporada",
  "comprar mercadería al por mayor y conseguir mejor precio",
  "mejorar el local y comprar equipos",
];

const SCHOOL_CAMPAIGN = new Set(["footwear", "apparel", "printing", "education"]);
const RAIN_SENSITIVE = new Set([
  "construction",
  "hardware_store",
  "metalworking",
  "mining",
  "furniture",
  "fishing",
  "transport",
]);

/** Giros de consumo diario: en febrero y marzo la familia gasta en útiles escolares. */
const EVERYDAY_SPENDING = new Set([
  "bakery",
  "grocery",
  "general_trade",
  "restaurant",
  "personal_services",
  "livestock",
  "other_business",
]);

/** "S/ 6,500" o "6 mil 500 soles", al azar, como lo anotaría el asesor. */
const soles = (amount: number) => {
  if (Math.random() < 0.5) return `S/ ${amount.toLocaleString("en-US")}`;
  const thousands = Math.floor(amount / 1000);
  const rest = amount % 1000;
  const words = thousands > 0 ? `${thousands} mil${rest ? ` ${rest}` : ""}` : String(rest);
  return `${words} soles`;
};

const listMonths = (months: number[]) => {
  const names = months.map((m) => MONTH_NAMES[m - 1]);
  return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} y ${names.at(-1)}`;
};

const monthsOf = (season: DemoMonthKind[], kind: DemoMonthKind) =>
  season.flatMap((k, i) => (k === kind ? [i + 1] : []));

/** Meses sin ingreso seguidos (pueden cruzar el año): de su primer mes al último. */
const noIncomeSpan = (months: number[]) => {
  const start = months.find((m) => !months.includes(m === 1 ? 12 : m - 1)) ?? months[0];
  const end = months.find((m) => !months.includes(m === 12 ? 1 : m + 1)) ?? months.at(-1)!;
  return [start, end] as const;
};

function strongReason(id: string, strong: number[]) {
  const reasons: string[] = [];
  const has = (...months: number[]) => months.some((m) => strong.includes(m));
  if (id === "agriculture") return " porque es la cosecha";
  if (SCHOOL_CAMPAIGN.has(id) && has(1, 2, 3)) reasons.push("la campaña escolar");
  if (id === "lodging_tourism" && has(1, 2)) reasons.push("el verano");
  if (["construction", "hardware_store", "metalworking"].includes(id) && has(5, 6, 7, 8, 9, 10))
    reasons.push("la temporada seca, cuando la gente construye");
  if (has(12)) reasons.push("las fiestas de fin de año");
  if (has(7)) reasons.push("Fiestas Patrias");
  if (has(5) && !reasons.length) reasons.push("el Día de la Madre");
  return reasons.length ? ` por ${reasons.slice(0, 2).join(" y ")}` : "";
}

function weakReason(id: string, weak: number[]) {
  const early = weak.some((m) => m <= 3);
  if (RAIN_SENSITIVE.has(id) && early) return " por las lluvias";
  if (EVERYDAY_SPENDING.has(id) && weak.some((m) => m === 2 || m === 3))
    return ", porque la gente gasta en útiles";
  return "";
}

function seasonSentences(business: Business, season: DemoMonthKind[]): string[] {
  const strong = monthsOf(season, "strong");
  const weak = monthsOf(season, "weak");
  const none = monthsOf(season, "none");
  const lines: string[] = [];
  if (none.length > 0) {
    const [from, to] = noIncomeSpan(none);
    const why =
      business.id === "fishing"
        ? "por la veda y el mar movido"
        : business.id === "agriculture" || business.sector === "agriculture"
          ? "porque está la siembra y el cultivo creciendo"
          : "porque cierra el negocio";
    lines.push(
      none.length === 1
        ? `En ${MONTH_NAMES[from - 1]} no tiene ingreso del negocio ${why}.`
        : `De ${MONTH_NAMES[from - 1]} a ${MONTH_NAMES[to - 1]} no tiene ingreso del negocio ${why}.`,
    );
  }
  if (strong.length > 0)
    lines.push(
      pick([
        `Le va mejor en ${listMonths(strong)}${strongReason(business.id, strong)}.`,
        `Vende más en ${listMonths(strong)}${strongReason(business.id, strong)}.`,
      ]),
    );
  if (weak.length > 0)
    lines.push(
      pick([
        `En ${listMonths(weak)} baja harto${weakReason(business.id, weak)}.`,
        `Las ventas le bajan en ${listMonths(weak)}${weakReason(business.id, weak)}.`,
      ]),
    );
  if (lines.length === 0) lines.push("Dice que vende parejo todo el año, sin meses muy distintos.");
  return lines;
}

/** Relato de la visita, listo para "Llenar el perfil". */
export function randomVisitConversation(business: Business | undefined): string {
  const id = business?.id ?? "";
  const name = business?.name ?? "comercio";
  const flow = randomCashFlow({ businessId: id });
  const season = randomSeason(id, business?.sector);
  const agro = id === "agriculture" || id === "agroexport" || business?.sector === "agriculture";
  const years = Math.floor(2 + Math.random() * 14);

  const opening = OPENING[id]
    ? pick(OPENING[id])
    : `Tiene un negocio de ${name.toLowerCase()}, que atiende con su familia.`;
  const sales = pick([
    `En un mes normal vende unos ${soles(flow.income)}, ni el mejor ni el peor.`,
    `Dice que en un mes típico saca más o menos ${soles(flow.income)} de ventas.`,
    `Sus ventas de un mes regular son de ${soles(flow.income)} aproximadamente.`,
  ]);
  const expenses = agro
    ? `Entre semilla, abono, jornales, agua de riego y los gastos de la casa se le van unos ${soles(flow.expenses)} al mes.`
    : pick([
        `Entre mercadería, alquiler y los gastos de la casa se le van unos ${soles(flow.expenses)} al mes.`,
        `Gasta alrededor de ${soles(flow.expenses)} mensuales sumando insumos, pasajes, luz, agua y comida.`,
        `Sus gastos del negocio y del hogar suman cerca de ${soles(flow.expenses)}.`,
      ]);
  const household =
    flow.householdIncome > 0
      ? pick([
          `Su pareja trabaja de mototaxista y aporta ${soles(flow.householdIncome)} al mes.`,
          `Su pareja trabaja en una agroexportadora y lleva ${soles(flow.householdIncome)} mensuales a la casa.`,
          `Una hija trabaja en una tienda y ayuda con ${soles(flow.householdIncome)}.`,
          `Alquila un cuarto y recibe ${soles(flow.householdIncome)} al mes.`,
        ])
      : pick(["Nadie más en la casa tiene ingresos fijos.", "No hay otros ingresos en el hogar."]);
  const debts =
    flow.debtPayments > 0
      ? pick([
          `Tiene un crédito en Mibanco y paga ${soles(flow.debtPayments)} al mes; está al día.`,
          `Paga una cuota de ${soles(flow.debtPayments)} en otra caja municipal.`,
          `Entre una tarjeta y un préstamo pequeño en otra entidad paga ${soles(flow.debtPayments)} mensuales.`,
        ])
      : pick(["No tiene deudas en otras entidades.", "Dice que no debe en ningún banco ni caja."]);
  const loan = randomLoanTerms(
    flow.income + flow.householdIncome - flow.expenses - flow.debtPayments,
  );
  const purpose = pick(PURPOSE[id] ?? GENERIC_PURPOSE);

  return [
    pick([
      "Visité el negocio a media mañana; atendió el titular.",
      "La visita fue en el local; conversé con la dueña mientras atendía.",
      "Hice la visita en el negocio y revisé su cuaderno de ventas.",
    ]),
    opening,
    `Lleva ${years} años en el rubro.`,
    sales,
    ...seasonSentences({ id, name, sector: business?.sector }, season),
    expenses,
    household,
    debts,
    `Pide unos ${soles(loan.amount)} a ${loan.termMonths} meses para ${purpose}.`,
  ].join(" ");
}
