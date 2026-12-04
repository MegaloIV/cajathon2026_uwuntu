"""Historial de evaluaciones y región del perfil contra un Postgres desechable (--db-url).

SQL de `list_evaluations` y `fetch_evaluation_detail` (app/db/evaluations.py), y la columna
`perfiles.region` de la migración 20261204000008_perfiles_region.
"""

from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest

from app.db.evaluations import (
    EvaluationAdvisor,
    EvaluationFilters,
    EvaluationNotFoundError,
    NewEvaluation,
    fetch_evaluation,
    fetch_evaluation_detail,
    fetch_plan_b_state,
    insert_evaluation,
    list_advisors,
    list_evaluations,
)
from app.db.profiles import Profile, fetch_profile


def _schedules(plan_b: bool) -> dict:
    return {
        "schedules": [
            {"kind": "fixed", "p_late_weighted": 0.30, "plan_b": None},
            {"kind": "seasonal", "p_late_weighted": 0.20, "plan_b": None},
            {
                "kind": "seasonal_plan_b",
                "p_late_weighted": 0.10,
                "plan_b": {"trigger": "ENFEN en alerta"} if plan_b else None,
            },
        ]
    }


@pytest.fixture
def db(conn) -> Iterator[psycopg.Connection]:
    """Dos zonas en regiones distintas y dos giros."""
    conn.execute(
        "truncate public.evaluations, public.business_types, public.zones restart identity cascade"
    )
    conn.execute(
        "insert into public.business_types (id, name, bcrp_sector) values "
        "('footwear', 'Calzado', 'manufacturing'), ('agriculture', 'Palta', 'agriculture')"
    )
    conn.execute(
        "insert into public.zones (id, name, province, region) values "
        "('el_porvenir', 'El Porvenir', 'Trujillo', 'La Libertad'), "
        "('castilla', 'Castilla', 'Piura', 'Piura')"
    )
    yield conn
    conn.execute("reset role")


def _save(
    db,
    *,
    advisor: UUID | None = None,
    zone: str = "el_porvenir",
    business_type: str = "footwear",
    plan_b: bool = True,
    amount: object = 15000,
) -> UUID:
    evaluation = NewEvaluation(
        id=uuid4(),
        business_type_id=business_type,
        zone_id=zone,
        request={"business_type": business_type, "zone": zone, "amount": amount, "term_months": 12},
        response=_schedules(plan_b),
        compute_time_ms=50,
        demo_data=False,
        advisor_id=advisor,
    )
    insert_evaluation(db, evaluation)
    return evaluation.id


def _ids(db, **filters) -> list[UUID]:
    return [e.id for e in list_evaluations(db, EvaluationFilters(**filters)).items]


def _user(db) -> UUID:
    user = uuid4()
    db.execute("insert into auth.users (id, raw_user_meta_data) values (%s, '{}')", (user,))
    return user


def test_lists_newest_first_with_summary(db):
    first = _save(db, plan_b=False)
    second = _save(db, plan_b=True)
    page = list_evaluations(db, EvaluationFilters())
    assert [e.id for e in page.items] == [second, first]
    assert page.has_more is False
    newest, oldest = page.items
    assert (newest.recommended_kind, newest.p_late_weighted) == ("seasonal_plan_b", 0.10)
    assert (oldest.recommended_kind, oldest.p_late_weighted) == ("seasonal", 0.20)
    assert (newest.amount, newest.term_months) == (15000.0, 12)
    assert (newest.zone_name, newest.region, newest.business_type_name) == (
        "El Porvenir",
        "La Libertad",
        "Calzado",
    )
    assert (newest.plan_b_status, newest.has_plan_b_offer) == ("not_offered", True)


def test_paginates_with_limit_and_offset(db):
    saved = [_save(db) for _ in range(5)]
    newest_first = saved[::-1]
    first = list_evaluations(db, EvaluationFilters(limit=2))
    last = list_evaluations(db, EvaluationFilters(limit=2, offset=4))
    assert [e.id for e in first.items] == newest_first[:2]
    assert first.has_more is True
    assert [e.id for e in last.items] == newest_first[4:]
    assert last.has_more is False


def test_filters_by_advisor_region_zone_and_business_type(db):
    mine, other = _user(db), _user(db)
    own_north = _save(db, advisor=mine)
    own_piura = _save(db, advisor=mine, zone="castilla", business_type="agriculture")
    other_north = _save(db, advisor=other)
    assert set(_ids(db, advisor_id=mine)) == {own_north, own_piura}
    assert set(_ids(db, region="La Libertad")) == {own_north, other_north}
    assert _ids(db, region="Piura") == [own_piura]
    assert _ids(db, zone_id="castilla") == [own_piura]
    assert _ids(db, business_type_id="agriculture") == [own_piura]
    assert _ids(db, advisor_id=other, region="Piura") == []


def test_unreadable_amount_reads_as_none(db):
    _save(db, amount="mucho")
    assert list_evaluations(db, EvaluationFilters()).items[0].amount is None


def test_detail_has_summary_request_and_response(db):
    evaluation_id = _save(db, zone="castilla")
    detail = fetch_evaluation_detail(db, evaluation_id)
    assert detail.summary.id == evaluation_id
    assert detail.summary.region == "Piura"
    assert detail.request["zone"] == "castilla"
    assert detail.response == _schedules(True)


def test_detail_of_missing_evaluation_raises(db):
    with pytest.raises(EvaluationNotFoundError):
        fetch_evaluation_detail(db, uuid4())


def test_stored_evaluation_and_plan_b_state_know_the_region(db):
    evaluation_id = _save(db, zone="castilla")
    stored = fetch_evaluation(db, evaluation_id)
    assert stored is not None
    assert stored.zone_region == "Piura"
    assert fetch_plan_b_state(db, evaluation_id).region == "Piura"


# ---------------------------------------------------------------------------------
# Nombre y agencia del asesor (left join con perfiles) y asesores para el filtro
# ---------------------------------------------------------------------------------


@pytest.fixture
def advisors(db) -> Iterator[tuple[UUID, UUID, UUID]]:
    """Un asesor con nombre y agencia, uno con el nombre en blanco y uno sin fila en perfiles."""
    named, unnamed, without_profile = _user(db), _user(db), _user(db)
    db.execute(
        "update public.perfiles set nombre = ' Ana Torres ', agencia = 'Agencia Centro' "
        "where id = %s",
        (named,),
    )
    db.execute("update public.perfiles set nombre = '', agencia = ' ' where id = %s", (unnamed,))
    db.execute("delete from public.perfiles where id = %s", (without_profile,))
    yield named, unnamed, without_profile
    db.execute("delete from auth.users where id in (%s, %s, %s)", (named, unnamed, without_profile))


def test_list_and_detail_bring_the_advisor_name_from_perfiles(db, advisors):
    named, unnamed, without_profile = advisors
    by_named = _save(db, advisor=named)
    by_unnamed = _save(db, advisor=unnamed)
    by_orphan = _save(db, advisor=without_profile)
    anonymous = _save(db)
    page = list_evaluations(db, EvaluationFilters())
    assert {e.id: (e.advisor_name, e.advisor_agency) for e in page.items} == {
        by_named: ("Ana Torres", "Agencia Centro"),
        by_unnamed: (None, None),  # en blanco: el frontend cae al id corto
        by_orphan: (None, None),  # sin fila en perfiles: la evaluación igual aparece
        anonymous: (None, None),
    }
    detail = fetch_evaluation_detail(db, by_named)
    assert (detail.summary.advisor_name, detail.summary.advisor_agency) == (
        "Ana Torres",
        "Agencia Centro",
    )
    assert fetch_evaluation_detail(db, by_orphan).summary.advisor_name is None


def test_advisors_with_evaluations_by_name_and_region(db, advisors):
    named, unnamed, without_profile = advisors
    _save(db, advisor=named)
    _save(db, advisor=named, zone="castilla", business_type="agriculture")
    _save(db, advisor=unnamed, zone="castilla", business_type="agriculture")
    _save(db, advisor=without_profile)
    _save(db)  # sin asesor: no entra en el filtro
    everyone = list_advisors(db)
    assert everyone[0] == EvaluationAdvisor(named, "Ana Torres", "Agencia Centro", 2)
    assert {(a.id, a.name, a.evaluations) for a in everyone[1:]} == {
        (unnamed, None, 1),
        (without_profile, None, 1),
    }
    assert list_advisors(db, "Piura") == [
        EvaluationAdvisor(named, "Ana Torres", "Agencia Centro", 1),
        EvaluationAdvisor(unnamed, None, None, 1),
    ]
    assert list_advisors(db, "Lima") == []


# ---------------------------------------------------------------------------------
# perfiles.region
# ---------------------------------------------------------------------------------


def test_profile_region_is_null_until_the_team_assigns_it(db):
    user = _user(db)
    try:
        assert fetch_profile(db, user) == Profile("asesor", None)
        db.execute(
            "update public.perfiles set rol = 'gerente', region = 'Piura' where id = %s", (user,)
        )
        assert fetch_profile(db, user) == Profile("gerente", "Piura")
    finally:
        db.execute("delete from auth.users where id = %s", (user,))


def test_profile_region_must_be_in_the_zone_catalog(db):
    user = _user(db)
    try:
        with pytest.raises(psycopg.errors.CheckViolation):
            db.execute("update public.perfiles set region = 'Atlántida' where id = %s", (user,))
    finally:
        db.execute("delete from auth.users where id = %s", (user,))


def test_profile_without_row_is_none(db):
    assert fetch_profile(db, uuid4()) is None


@pytest.mark.parametrize(
    "change",
    [
        "update public.perfiles set region = null",
        "update public.perfiles set region = 'La Libertad'",
        "update public.perfiles set rol = 'gerente'",
    ],
)
def test_users_cannot_change_their_own_region_or_role(db, change):
    user = _user(db)
    db.execute("update public.perfiles set region = 'Piura' where id = %s", (user,))
    try:
        db.execute("set role authenticated")
        db.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(user),))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(change)
        db.execute("reset role")
        assert fetch_profile(db, user) == Profile("asesor", "Piura")
    finally:
        db.execute("reset role")
        db.execute("delete from auth.users where id = %s", (user,))


def test_users_can_still_change_their_name(db):
    user, other = _user(db), _user(db)
    try:
        db.execute("set role authenticated")
        db.execute("select set_config('request.jwt.claim.sub', %s, false)", (str(user),))
        db.execute("update public.perfiles set nombre = 'Ana', agencia = 'Trujillo'")
        db.execute("reset role")
        names = dict(db.execute("select id, nombre from public.perfiles").fetchall())
        assert names[user] == "Ana"
        assert names[other] is None  # el RLS solo deja tocar el perfil propio
    finally:
        db.execute("reset role")
        db.execute("delete from auth.users where id in (%s, %s)", (user, other))
