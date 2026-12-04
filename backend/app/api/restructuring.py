"""Reprogramación y refinanciamiento de créditos que ya existen: simulación y solicitudes.

Entrevista con el experto financiero: el asesor reprograma SOLO si el cliente lo solicita,
hace una nueva evaluación (flujo de caja completo), revisa en la central de riesgos que no
esté sobreendeudado, le envía la simulación y, si el cliente acepta, confirma y se emite
el contrato nuevo. Como el plan B (api/evaluations.py): un solo `POST /{id}/status` con
la acción en el cuerpo, `allowed_actions` para los botones y el historial de estados.

Alcance, como `GET /evaluations`: el asesor ve las suyas; el gerente, todas, o solo las de
zonas de su región si es gerente regional (`perfiles.region`). Por eso cada solicitud nueva
guarda la zona del negocio (`zone_id`, obligatoria).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg.errors import ForeignKeyViolation

from app.api.auth import CurrentUser, CurrentUserDep
from app.api.deps import CatalogDep, ParametersDep, RestructuringStoreDep
from app.api.responses import UNPROCESSABLE, Responses, error
from app.db.restructuring import (
    Contract,
    InvalidRestructuringTransitionError,
    NewRestructuringRequest,
    RestructuringNotFoundError,
    RestructuringStore,
    RestructuringUnavailableError,
    StoredRestructuringRequest,
    allowed_actions,
)
from app.domain.restructuring import repayment_capacity, simulate_restructuring
from app.schemas.restructuring import (
    RepaymentCapacityModel,
    RestructuringActionRequest,
    RestructuringChangeModel,
    RestructuringContractModel,
    RestructuringEvaluationRequest,
    RestructuringEvaluationResponse,
    RestructuringOptionModel,
    RestructuringRequest,
    RestructuringRequestCreate,
    RestructuringRequestDetail,
    RestructuringRequestList,
    RestructuringRequestSummary,
    RestructuringResponse,
)

router = APIRouter(prefix="/restructuring", tags=["restructuring"])

# 503 ya viene de api/router.py (sin Supabase u OFFLINE_MODE: NO_DATABASE).
_NOT_FOUND: Responses = error(
    status.HTTP_404_NOT_FOUND, "No existe la solicitud, es de otro asesor o de otra región"
)
_CONFLICT: Responses = error(
    status.HTTP_409_CONFLICT, "La acción no es válida desde el estado actual"
)

NO_DATABASE = (
    "Las solicitudes de reprogramación necesitan la base de datos y la API está trabajando "
    "sin Supabase (OFFLINE_MODE o sin DATABASE_URL). La simulación sí funciona."
)
DATABASE_DOWN = "Supabase no respondió: intenta de nuevo en unos segundos."
OVER_INDEBTEDNESS_BEFORE_CONFIRM = (
    "Antes de confirmar, revisa en la central de riesgos (Sentinel, Equifax) si el cliente "
    "sacó créditos en otras entidades desde el desembolso. Si los tiene, hay "
    "sobreendeudamiento: reprogramar solo patearía el problema al final."
)
_CONTRACT_PREFIX = {"reschedule": "RP", "refinance": "RF"}
_LIMA = ZoneInfo("America/Lima")


@router.post("/simulation", responses=UNPROCESSABLE)
def simulate(payload: RestructuringRequest) -> RestructuringResponse:
    """Compara reprogramar y refinanciar, para el cliente y para la Caja.

    Solo simula: nada se aplica sin la solicitud y la aceptación del cliente. Si la
    reprogramación no aplica (p. ej. la cuota no cubre los intereses), devuelve solo el
    refinanciamiento con el motivo en sus avisos.
    """
    try:
        options = simulate_restructuring(
            outstanding_principal=payload.outstanding_principal,
            total_debt=payload.total_debt,
            annual_rate=payload.annual_rate,
            affordable_installment=payload.affordable_installment,
            refinance_term_months=payload.refinance_term_months,
            start_month=payload.start_date(),
            grace_months=payload.grace_months,
            grace_kind=payload.grace_kind,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return RestructuringResponse(options=[RestructuringOptionModel.from_domain(o) for o in options])


# ---------------------------------------------------------------------------------
# Nueva evaluación: cuota pagable desde el flujo de caja y opciones
# ---------------------------------------------------------------------------------


def _evaluate(
    evaluation: RestructuringEvaluationRequest, surplus_alpha: float
) -> RestructuringEvaluationResponse:
    """Calcula la cuota pagable del flujo de caja y simula las opciones (422 si no se puede)."""
    try:
        capacity = repayment_capacity(evaluation.profile.to_domain(), surplus_alpha)
        options = simulate_restructuring(
            outstanding_principal=evaluation.outstanding_principal,
            total_debt=evaluation.total_debt,
            annual_rate=evaluation.annual_rate,
            affordable_installment=capacity.affordable_installment,
            refinance_term_months=evaluation.refinance_term_months,
            start_month=evaluation.start_date(),
            grace_months=evaluation.grace_months,
            grace_kind=evaluation.grace_kind,
        )
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(e)) from e
    return RestructuringEvaluationResponse(
        capacity=RepaymentCapacityModel.from_domain(capacity),
        options=[RestructuringOptionModel.from_domain(o) for o in options],
    )


@router.post("/evaluation", responses=UNPROCESSABLE)
def evaluate(
    payload: RestructuringEvaluationRequest, params: ParametersDep
) -> RestructuringEvaluationResponse:
    """Nueva evaluación: la cuota pagable sale del flujo de caja y se comparan las opciones.

    No guarda nada ni necesita la base: es el paso previo a registrar la solicitud.
    """
    return _evaluate(payload, params.surplus_alpha)


# ---------------------------------------------------------------------------------
# Solicitudes: requested → offered → accepted | rejected; accepted → confirmed
# ---------------------------------------------------------------------------------


def _require_store(store: RestructuringStoreDep) -> RestructuringStore:
    if store is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=NO_DATABASE)
    return store


RequiredStoreDep = Annotated[RestructuringStore, Depends(_require_store)]


@contextmanager
def _http_errors(request_id: UUID | None = None) -> Iterator[None]:
    """Traduce los errores de las solicitudes a 404, 409 y 503."""
    try:
        yield
    except RestructuringNotFoundError as e:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, detail=f"No existe la solicitud {request_id}."
        ) from e
    except InvalidRestructuringTransitionError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, detail=str(e)) from e
    except RestructuringUnavailableError as e:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=DATABASE_DOWN) from e


def _can_see(stored: StoredRestructuringRequest, user: CurrentUser) -> bool:
    """Asesor: sus solicitudes. Gerente: todas, o solo las de su región si tiene una."""
    if user.is_manager:
        return user.region is None or stored.zone_region == user.region
    return stored.advisor_id is None or stored.advisor_id == user.id


def _check_owner(stored: StoredRestructuringRequest, user: CurrentUser) -> None:
    """Solo ve y cambia la solicitud quien la tiene a su alcance (404 para no revelar)."""
    if not _can_see(stored, user):
        raise RestructuringNotFoundError(str(stored.id))


def _summary(s: StoredRestructuringRequest) -> RestructuringRequestSummary:
    option = s.chosen_option
    return RestructuringRequestSummary(
        id=s.id,
        advisor_id=s.advisor_id,
        advisor_name=s.advisor_name,
        advisor_agency=s.advisor_agency,
        created_at=s.created_at,
        zone_id=s.zone_id,
        zone_name=s.zone_name,
        region=s.zone_region,
        status=s.status,
        kind=option["kind"],
        regular_installment=option["regular_installment"],
        term_months=option["term_months"],
        contract_number=s.contract_number,
    )


def _detail(s: StoredRestructuringRequest) -> RestructuringRequestDetail:
    return RestructuringRequestDetail(
        **_summary(s).model_dump(),
        client_requested=s.client_requested,
        overindebtedness_checked=s.overindebtedness_checked,
        evaluation=RestructuringEvaluationRequest.model_validate(
            s.request["evaluation"], strict=False
        ),
        capacity=RepaymentCapacityModel.model_validate(s.request["capacity"]),
        chosen_option=RestructuringOptionModel.model_validate(s.chosen_option),
        allowed_actions=allowed_actions(s.status),
        over_indebtedness_reminder=OVER_INDEBTEDNESS_BEFORE_CONFIRM
        if s.status == "accepted"
        else None,
        contract=RestructuringContractModel.model_validate(s.contract) if s.contract else None,
        history=[
            RestructuringChangeModel(
                from_status=c.from_status,
                to_status=c.to_status,
                changed_by=c.changed_by,
                note=c.note,
                changed_at=c.changed_at,
            )
            for c in s.history
        ],
    )


def _contract(s: StoredRestructuringRequest, issued_on: date) -> Contract:
    """Contrato nuevo con las condiciones de la opción elegida."""
    option = RestructuringOptionModel.model_validate(s.chosen_option)
    number = f"{_CONTRACT_PREFIX[option.kind]}-{issued_on:%Y%m%d}-{s.id.hex[:8].upper()}"
    evaluation = RestructuringEvaluationRequest.model_validate(
        s.request["evaluation"], strict=False
    )
    body = RestructuringContractModel.build(number, issued_on, evaluation, option)
    return Contract(number=number, body=body.model_dump(mode="json"))


@router.post(
    "/requests",
    status_code=status.HTTP_201_CREATED,
    responses=UNPROCESSABLE,
)
def create_request(
    payload: RestructuringRequestCreate,
    store: RequiredStoreDep,
    user: CurrentUserDep,
    params: ParametersDep,
    catalog: CatalogDep,
) -> RestructuringRequestDetail:
    """Registra la solicitud del cliente con la nueva evaluación y la opción elegida.

    Exige `client_requested: true` (nunca de oficio) y la zona del negocio (`zone_id`, del
    catálogo; 422 si no existe). La cuota pagable sale del flujo de caja; si la opción
    elegida no aplica (p. ej. la cuota no cubre los intereses), 422.
    """
    if not any(z.id == payload.zone_id for z in catalog.zones):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Zona desconocida: {payload.zone_id!r}",
        )
    evaluated = _evaluate(payload.evaluation, params.surplus_alpha)
    chosen = next((o for o in evaluated.options if o.kind == payload.chosen_kind), None)
    if chosen is None:
        reasons = [n for o in evaluated.options for n in o.notices if "no disponible" in n]
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=reasons[0] if reasons else "La opción elegida no aplica",
        )
    new = NewRestructuringRequest(
        id=uuid4(),
        advisor_id=user.id,
        request={
            "evaluation": payload.evaluation.model_dump(mode="json"),
            **evaluated.model_dump(mode="json"),
        },
        chosen_option=chosen.model_dump(mode="json"),
        client_requested=payload.client_requested,
        overindebtedness_checked=payload.overindebtedness_checked,
        note=payload.note,
        zone_id=payload.zone_id,
    )
    with _http_errors(new.id):
        try:
            return _detail(store.create(new))
        except ForeignKeyViolation as e:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"La zona {payload.zone_id!r} no está en el catálogo de Supabase",
            ) from e


@router.get("/requests")
def list_requests(
    store: RequiredStoreDep,
    user: CurrentUserDep,
    limit: Annotated[int, Query(ge=1, le=100, description="Cuántas, las más recientes")] = 20,
) -> RestructuringRequestList:
    """Solicitudes recientes: el asesor ve las suyas; el gerente, todas.

    El gerente regional ve solo las de zonas de su región (`region` en la respuesta).
    """
    advisor_id = None if user.is_manager else user.id
    region = user.region if user.is_manager else None
    with _http_errors():
        stored = store.recent(advisor_id, limit, region)
    return RestructuringRequestList(requests=[_summary(s) for s in stored], region=region)


@router.get("/requests/{request_id}", responses=_NOT_FOUND)
def get_request(
    request_id: UUID, store: RequiredStoreDep, user: CurrentUserDep
) -> RestructuringRequestDetail:
    """Detalle de la solicitud: evaluación, opción elegida, acciones, historial y contrato."""
    with _http_errors(request_id):
        stored = store.get(request_id)
        _check_owner(stored, user)
        return _detail(stored)


@router.post("/requests/{request_id}/status", responses={**_NOT_FOUND, **_CONFLICT})
def change_status(
    request_id: UUID,
    change: RestructuringActionRequest,
    store: RequiredStoreDep,
    user: CurrentUserDep,
) -> RestructuringRequestDetail:
    """Registra una acción: `offer`, `accept`, `reject` o `confirm`.

    Solo `requested → offered`, `offered → accepted | rejected` y `accepted → confirmed`;
    lo demás responde 409. `confirm` exige `overindebtedness_checked: true` (422 si no) y
    emite el contrato nuevo con las condiciones de la opción elegida.
    """
    with _http_errors(request_id):
        stored = store.get(request_id)
        _check_owner(stored, user)
        contract = (
            _contract(stored, datetime.now(_LIMA).date()) if change.action == "confirm" else None
        )
        return _detail(store.change(request_id, change.action, change.note, user.id, contract))
