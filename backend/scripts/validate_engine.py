"""Valida todos los giros × zonas con los JSON de respaldo y genera el reporte."""

from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from time import perf_counter
from zoneinfo import ZoneInfo

from app.config import Settings
from app.datasets.context import LoadedData, load_data
from app.datasets.zone_activity import load_zone_activity, zone_seasons
from app.domain.contract import (
    ClientProfile,
    DataContext,
    LoanRequest,
    Parameters,
    Schedule,
    ScheduleResult,
)
from app.domain.engine import generate_schedules
from app.domain.metrics import lender_pv
from app.domain.optimizer import minimum_installment

ROOT = Path(__file__).resolve().parents[2]
FALLBACK = ROOT / "backend/data/fallback"
REPORT = ROOT / "docs/backend/validacion-motor.md"
TABLES = (
    "business_types",
    "zones",
    "sector_seasonality",
    "base_probabilities",
    "enfen_adjustment",
    "shock",
    "zone_exposure",
    "zone_monthly_risk",
    "sector_seasonality_bayes",  # temporada principal de los sectores
    "sector_income_volatility",  # volatilidad relativa por sector
    "supplier_business_types",  # contagio por rubro proveedor
)
# Actividad principal de cada zona: opcionales, sin ellas la temporada es solo la del giro.
ZONE_TABLES = ("zone_main_activity", "zone_activity_seasonality")
PRESSURE_STATS = ("fijo", "estacional", "plan B")  # cronogramas de la tabla de presión
PLAN_B_NOT_OFFERED = "El plan B no se ofrece"
PROFILES = {"holgado": 8000.0, "medio": 6000.0, "ajustado": 5000.0}
NOTICE_TYPES = ("relajó ε", "solo capacidad", "supera capacidad", "fijo")
GUARANTEES = (
    "3 cronogramas",
    "VP ≥ VP fijo",
    "Cuota mínima fuera de gracia",
    "VP aceptado ≥ VP fijo",
    "Plan B mejora strong_nino",
    "Plan B en zona de riesgo",
    "Tiempo < 5 s",
    "Ejecución sin excepciones",
)
PV_TOLERANCE = 1e-9


def load_fallback() -> LoadedData:
    """Usa el cargador de la API aislando los JSON de cualquier Parquet local."""
    missing = [f"{name}.json" for name in TABLES if not (FALLBACK / f"{name}.json").is_file()]
    if missing:
        raise FileNotFoundError(f"Faltan JSON necesarios en {FALLBACK}: {', '.join(missing)}")
    with TemporaryDirectory(prefix="validate-engine-") as temporary:
        data_dir = Path(temporary)
        (data_dir / "fallback").mkdir()
        for name in TABLES:
            copyfile(FALLBACK / f"{name}.json", data_dir / "fallback" / f"{name}.json")
        for name in ZONE_TABLES:
            if (FALLBACK / f"{name}.json").is_file():
                copyfile(FALLBACK / f"{name}.json", data_dir / "fallback" / f"{name}.json")
        loaded = load_data(data_dir)
        # Igual que el lifespan de la API: el contexto lleva la temporada de cada zona.
        zone_season = zone_seasons(load_zone_activity(data_dir))
        loaded = replace(loaded, context=replace(loaded.context, zone_season=zone_season))
    if loaded.is_demo:
        raise ValueError("Los JSON no permiten cargar el catálogo real; se rechaza la demo.")
    return loaded


def default_parameters() -> Parameters:
    """Toma los valores declarados en Settings sin consultar .env ni el entorno."""
    settings = Settings.model_construct()
    return Parameters(
        late_epsilon=settings.late_epsilon,
        surplus_alpha=settings.surplus_alpha,
        capacity_beta=settings.capacity_beta,
        zone_alert_threshold=settings.zone_alert_threshold,
        total_cost_cap=settings.total_cost_cap,
        seed=settings.seed,
        n_paths=200,
    )


def make_request(business_type: str, zone: str, profile: str) -> LoanRequest:
    """Arma un préstamo sin meses declarados ni otros ingresos o deudas."""
    return LoanRequest(
        business_type,
        zone,
        15000.0,
        12,
        0.35,
        date(2027, 1, 1),
        ClientProfile([], [], [], PROFILES[profile], 2500.0),
    )


def check_guarantees(
    req: LoanRequest,
    result: ScheduleResult,
    elapsed: float,
    ctx: DataContext,
    p: Parameters,
) -> list[tuple[str, str]]:
    """Devuelve las garantías incumplidas con sus valores, sin detener el barrido."""
    errors: list[tuple[str, str]] = []
    if not elapsed < 5:
        errors.append(("Tiempo < 5 s", f"tiempo={elapsed:.9f} s"))
    kinds = [schedule.kind for schedule in result.schedules]
    if sorted(kinds) != ["fixed", "seasonal", "seasonal_plan_b"]:
        errors.append(("3 cronogramas", f"tipos={kinds!r}"))
        return errors
    schedules = {schedule.kind: schedule for schedule in result.schedules}
    fixed = schedules["fixed"]
    reference = lender_pv([value for _, value, _ in fixed.installments], req.annual_rate)
    minimum = minimum_installment(fixed.installments[0][1])
    for schedule in result.schedules:
        values = [value for _, value, _ in schedule.installments]
        pv = lender_pv(values, req.annual_rate)
        if not (pv >= reference - PV_TOLERANCE and schedule.lender_pv >= reference - PV_TOLERANCE):
            errors.append(
                (
                    "VP ≥ VP fijo",
                    f"{schedule.kind}: VP={pv!r}, "
                    f"VP informado={schedule.lender_pv!r}, VP fijo={reference!r}",
                )
            )
        grace = set(schedule.grace_period.months) if schedule.grace_period else set()
        payments = [(month, value) for month, value, _ in schedule.installments]
        offer = schedule.plan_b
        if offer is not None:
            payments += offer.installments_if_accepted
            accepted_pv = lender_pv([v for _, v in offer.installments_if_accepted], req.annual_rate)
            if not accepted_pv >= reference - PV_TOLERANCE:
                errors.append(
                    (
                        "VP aceptado ≥ VP fijo",
                        f"VP aceptado={accepted_pv!r}, "
                        f"VP fijo={reference!r}, cuotas={offer.installments_if_accepted!r}",
                    )
                )
            seasonal_pressure = schedules["seasonal"].p_payment_pressure["strong_nino"]
            reserve_pressure = schedule.p_payment_pressure["strong_nino"]
            if not reserve_pressure < seasonal_pressure:
                errors.append(
                    (
                        "Plan B mejora strong_nino",
                        f"presión aceptado={reserve_pressure!r}, "
                        f"presión estacional={seasonal_pressure!r}",
                    )
                )
            peak = float(ctx.zone_monthly_risk[req.zone].max())
            if not peak >= p.zone_alert_threshold:
                errors.append(
                    (
                        "Plan B en zona de riesgo",
                        f"riesgo máximo={peak!r}, umbral={p.zone_alert_threshold!r}",
                    )
                )
        for month, value in payments:
            if month not in grace and not value >= minimum:
                errors.append(
                    (
                        "Cuota mínima fuera de gracia",
                        f"{schedule.kind}, mes={month}, cuota={value!r}, mínimo={minimum!r}",
                    )
                )
    return errors


def classify_notices(notices: list[str]) -> set[str]:
    """Clasifica los avisos del estacional; excluye los avisos de oferta de plan B."""
    categories: set[str] = set()
    for notice in notices:
        if "Se relajó ε" in notice:
            categories.add("relajó ε")
        elif "se respeta la regla de capacidad" in notice:
            categories.add("solo capacidad")
        elif "supera la capacidad" in notice or "no alcanza para pagar" in notice:
            categories.add("supera capacidad")
        elif "se usa el fijo" in notice:
            categories.add("fijo")
    return categories


@dataclass
class Summary:
    """Acumula resultados sin guardar todos los cronogramas en memoria."""

    outcomes: dict[str, Counter[str]] = field(
        default_factory=lambda: {p: Counter() for p in PROFILES}
    )
    notices: dict[str, Counter[str]] = field(
        default_factory=lambda: {p: Counter() for p in PROFILES}
    )
    no_improvement: dict[str, Counter[str]] = field(default_factory=dict)
    plan_b_zones: dict[str, Counter[str]] = field(default_factory=dict)
    pressure: dict[str, Counter[str]] = field(
        default_factory=lambda: {p: Counter() for p in PROFILES}
    )
    pressure_sums: dict[str, dict[str, float]] = field(
        default_factory=lambda: {p: {} for p in PROFILES}
    )
    runs: Counter[str] = field(default_factory=Counter)
    errors: list[tuple[str, str]] = field(default_factory=list)
    maximum: float = 0.0
    slowest: str = ""


def record_pressure(
    summary: Summary,
    profile: str,
    schedules: dict[str, Schedule],
    notices: list[str],
) -> None:
    """Acumula la presión de pago: estacional frente al fijo, y el plan B frente al estacional."""
    fixed, seasonal = schedules["fixed"], schedules["seasonal"]
    counts, sums = summary.pressure[profile], summary.pressure_sums[profile]
    weighted = (seasonal.p_payment_pressure_weighted, fixed.p_payment_pressure_weighted)
    counts[
        "mejora"
        if weighted[0] < weighted[1]
        else "empate"
        if weighted[0] == weighted[1]
        else "empeora"
    ] += 1
    if any(PLAN_B_NOT_OFFERED in notice for notice in notices):
        counts["plan B no ofrecido"] += 1
    summary.runs[profile] += 1
    reserve = schedules.get("seasonal_plan_b")
    for label, schedule in zip(PRESSURE_STATS, (fixed, seasonal, reserve), strict=True):
        if schedule is None:
            continue
        for scenario in ("normal", "strong_nino"):
            key = f"{label}/{scenario}"
            sums[key] = sums.get(key, 0.0) + schedule.p_payment_pressure[scenario]
        sums[f"{label}/ponderada"] = (
            sums.get(f"{label}/ponderada", 0.0) + schedule.p_payment_pressure_weighted
        )


def record_expectations(
    summary: Summary,
    req: LoanRequest,
    profile: str,
    result: ScheduleResult,
    ctx: DataContext,
) -> None:
    """Registra mejora, ofertas y causas probables de cada combinación sin mejora."""
    schedules = {schedule.kind: schedule for schedule in result.schedules}
    if "fixed" not in schedules or "seasonal" not in schedules:
        return
    fixed = schedules["fixed"].p_late["normal"]
    seasonal = schedules["seasonal"].p_late["normal"]
    record_pressure(summary, profile, schedules, result.notices)
    outcome = "mejora" if seasonal < fixed else "empate" if seasonal == fixed else "empeora"
    summary.outcomes[profile][outcome] += 1
    categories = classify_notices(result.notices)
    summary.notices[profile].update(categories or {"sin aviso"})
    if any(schedule.plan_b is not None for schedule in result.schedules):
        summary.outcomes[profile]["plan B"] += 1
        summary.plan_b_zones.setdefault(req.zone, Counter())[profile] += 1
    if outcome != "mejora":
        factors = ctx.seasonality[req.business_type]
        causes = []
        if factors.max() / factors.min() < 1.2:
            causes.append("sin temporada marcada")
        causes.extend(sorted(categories))
        causes.append(f"{outcome} (P fijo={fixed:g}, P estacional={seasonal:g})")
        cause = f"{profile}: " + "; ".join(causes)
        summary.no_improvement.setdefault(req.business_type, Counter())[cause] += 1


def write_report(data: LoadedData, p: Parameters, summary: Summary, total: float) -> None:
    """Escribe el resumen reproducible y todos los errores con el caso exacto."""
    combinations = len(data.business_types) * len(data.zones)
    error_counts = Counter(category for category, _ in summary.errors)
    lines = [
        "# Validación del motor con contexto real",
        "",
        f"Fecha: {datetime.now(ZoneInfo('America/Lima')).isoformat(timespec='seconds')}.",
        "",
        f"Fuente: `backend/data/fallback/*.json` ({len(TABLES)} tablas y las de actividad "
        "de zona; copia temporal sin Parquet), "
        "cargadas con `app.datasets.context.load_data`, igual que la API. "
        "No se usa el contexto de demostración.",
        "",
        f"Catálogo: **{len(data.business_types)} giros × {len(data.zones)} zonas = "
        f"{combinations} combinaciones**, tres perfiles: "
        f"**{combinations * len(PROFILES)} ejecuciones**.",
        "",
        "Préstamo: S/ 15 000, 12 meses, TEA 0.35, inicio 2027-01, ENFEN `alert`. "
        "Ingreso/gastos: holgado 8000/2500, medio 6000/2500, ajustado 5000/2500. "
        "Sin meses declarados; otros ingresos y deudas: 0.",
        "",
        "Parámetros por defecto de `app/config.py`, sin .env ni entorno: "
        + ", ".join(f"`{key}={value}`" for key, value in asdict(p).items())
        + ".",
        "",
        f"Tiempo total del barrido: **{total:.2f} s**; máximo por ejecución del motor: "
        f"**{summary.maximum:.6f} s** ({summary.slowest}). "
        "El total incluye carga, validaciones y diagnóstico; excluye escritura del reporte.",
        "",
        "## Garantías",
        "",
        "| Garantía | Resultado |",
        "| --- | --- |",
    ]
    lines.extend(
        f"| {name} | {'ERROR: ' + str(error_counts[name]) if error_counts[name] else 'OK'} |"
        for name in GUARANTEES
    )
    lines += [
        "",
        "VP recalculado desde las cuotas y contrastado con el informado; tolerancia "
        "numérica de S/ 1e-9. Se revisan también las cuotas aceptadas del plan B. "
        "Su riesgo usa la métrica del motor, condicionada a aceptación. "
        "Estos perfiles no declaran gracia; el ENFEN está en alerta en todos los casos.",
        "",
        "## Expectativas por perfil",
        "",
        "| Perfil | Mejora normal | Empate | Empeora | Con plan B |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for profile, counts in summary.outcomes.items():
        lines.append(
            f"| {profile} | {counts['mejora']} | {counts['empate']} | "
            f"{counts['empeora']} | {counts['plan B']} |"
        )
    lines += [
        "",
        "## Avisos del estacional",
        "",
        "| Perfil | Relajó ε | Solo capacidad | Supera capacidad | Fijo | Sin aviso |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for profile, counts in summary.notices.items():
        lines.append(
            f"| {profile} | "
            + " | ".join(str(counts[k]) for k in (*NOTICE_TYPES, "sin aviso"))
            + " |"
        )
    lines += [
        "",
        "## Presión de pago",
        "",
        "Presión de pago: probabilidad de que alguna cuota supere el excedente de su mes "
        "(`p_payment_pressure`), promedio de todas las ejecuciones del perfil. "
        "En el plan B (si no se ofrece, es el estacional) se usan las cuotas aceptadas. "
        "Ponderada = por la probabilidad de cada escenario con el ENFEN en alerta. "
        "El estacional se compara con el fijo por la presión ponderada; el plan B "
        "se ofrece solo si baja la presión en `strong_nino` frente al estacional.",
        "",
        "| Perfil | Estacional mejora | Empate | Empeora | Plan B no ofrecido |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for profile, counts in summary.pressure.items():
        lines.append(
            f"| {profile} | {counts['mejora']} | {counts['empate']} | {counts['empeora']} | "
            f"{counts['plan B no ofrecido']} |"
        )
    lines += [
        "",
        "| Perfil | Cronograma | normal | strong_nino | ponderada |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for profile, sums in summary.pressure_sums.items():
        for label in PRESSURE_STATS:
            runs = summary.runs[profile]
            lines.append(
                f"| {profile} | {label} | "
                + " | ".join(
                    f"{sums[f'{label}/{k}'] / runs:.3f}"
                    for k in ("normal", "strong_nino", "ponderada")
                )
                + " |"
            )
    lines += [
        "",
        "## Diez giros con más casos sin mejora",
        "",
        "Orden por cantidad de casos (zona × perfil), desempate por id. "
        "Diagnóstico probable, no causal: amplitud = máximo/mínimo de los 12 factores; "
        "sin temporada marcada si < 1.2. Empates y empeoramientos usan P(atraso) "
        "empírica con 200 trayectorias (resolución 0.005).",
        "",
        "| Giro | Casos | Amplitud | Causa (casos) |",
        "| --- | ---: | ---: | --- |",
    ]
    names = {business.id: business.name for business in data.business_types}
    ranked = sorted(
        summary.no_improvement, key=lambda key: (-summary.no_improvement[key].total(), key)
    )
    for business_type in ranked[:10]:
        counts = summary.no_improvement[business_type]
        factors = data.context.seasonality[business_type]
        causes = "; ".join(f"{cause}: {count}" for cause, count in sorted(counts.items()))
        lines.append(
            f"| {business_type} — {names[business_type]} | {counts.total()} | "
            f"{factors.max() / factors.min():.3f} | {causes} |"
        )
    lines += [
        "",
        f"Zonas con plan B: **{len(summary.plan_b_zones)}**. "
        "Conteos por perfil: holgado / medio / ajustado.",
        "",
    ]
    for zone in sorted(data.zones, key=lambda item: item.id):
        if zone.id in summary.plan_b_zones:
            counts = summary.plan_b_zones[zone.id]
            lines.append(
                f"- {zone.id} — {zone.name}: " + " / ".join(str(counts[p]) for p in PROFILES) + "."
            )
    if data.notices:
        lines += ["", "Avisos del cargador: " + " ".join(data.notices)]
    if summary.errors:
        lines += ["", "## Errores (casos exactos)", ""]
        lines.extend(f"- **{category}**: {detail}" for category, detail in summary.errors)
    lines += [
        "",
        "Reproducir desde `backend/`: `uv run python -m scripts.validate_engine`. "
        "El script termina con código 1 si falla una garantía. "
        "`scripts/` pertenece a Jeffry; no se modifica el motor.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    """Recorre el catálogo completo y devuelve un código de salida verificable."""
    started = perf_counter()
    data = load_fallback()
    parameters = default_parameters()
    summary = Summary()
    for profile in PROFILES:
        for business in sorted(data.business_types, key=lambda item: item.id):
            for zone in sorted(data.zones, key=lambda item: item.id):
                req = make_request(business.id, zone.id, profile)
                case = f"giro={business.id}, zona={zone.id}, perfil={profile}"
                before = perf_counter()
                try:
                    result = generate_schedules(req, "alert", data.context, parameters)
                except Exception as exc:  # registra el caso y continúa el resto del catálogo
                    summary.errors.append(("Ejecución sin excepciones", f"{case}: {exc!r}"))
                    continue
                elapsed = perf_counter() - before
                if elapsed > summary.maximum:
                    summary.maximum, summary.slowest = elapsed, case
                errors = check_guarantees(req, result, elapsed, data.context, parameters)
                summary.errors.extend(
                    (category, f"{case}: {detail}") for category, detail in errors
                )
                record_expectations(summary, req, profile, result, data.context)
        print(f"Perfil {profile} completo: {dict(summary.outcomes[profile])}", flush=True)
    total = perf_counter() - started
    write_report(data, parameters, summary, total)
    print(f"Reporte: {REPORT}; tiempo={total:.2f} s; errores={len(summary.errors)}")
    return int(bool(summary.errors))


if __name__ == "__main__":
    raise SystemExit(main())
