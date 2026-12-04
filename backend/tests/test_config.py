"""Configuración: los parámetros fuera de rango detienen el arranque con un mensaje claro."""

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.domain import collection, planning


def _settings(**values: object) -> Settings:
    """Settings sin leer `.env`, solo con lo que se pasa (como en tests/api/conftest.py)."""
    return Settings(_env_file=None, **values)  # pyright: ignore[reportCallIssue]


def test_defaults_are_valid():
    s = _settings()
    assert 0 < s.capacity_beta <= s.surplus_alpha <= 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("surplus_alpha", 0.0),
        ("surplus_alpha", -0.2),
        ("surplus_alpha", 1.01),
        ("surplus_alpha", "nan"),
        ("surplus_alpha", "inf"),
        ("late_epsilon", 0.0),
        ("late_epsilon", 1.0),
        ("late_epsilon", -0.1),
        ("late_epsilon", "nan"),
        ("capacity_beta", -0.01),
        ("capacity_beta", 1.5),
        ("total_cost_cap", -0.05),
        ("total_cost_cap", 2.0),
        ("zone_alert_threshold", 0.0),
        ("zone_alert_threshold", 1.2),
        ("seed", -1),
        ("db_pool_min", -1),
        ("db_pool_max", 0),
        ("db_pool_max", 1000),
        ("llm_model", ""),
    ],
)
def test_out_of_range_parameter_is_rejected(field, value):
    with pytest.raises(ValidationError):
        _settings(**{field: value})


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("surplus_alpha", 1.0),
        ("late_epsilon", 0.5),
        ("capacity_beta", 0.0),
        ("total_cost_cap", 0.0),
        ("zone_alert_threshold", 1.0),
        ("seed", 0),
        ("db_pool_min", 0),
    ],
)
def test_parameter_at_the_edge_is_accepted(field, value):
    assert getattr(_settings(**{field: value}), field) == value


def test_capacity_beta_cannot_exceed_surplus_alpha():
    with pytest.raises(ValidationError, match="CAPACITY_BETA"):
        _settings(capacity_beta=0.7, surplus_alpha=0.6)


def test_pool_min_cannot_exceed_pool_max():
    with pytest.raises(ValidationError, match="DB_POOL_MIN"):
        _settings(db_pool_min=6, db_pool_max=5)


@pytest.mark.parametrize(
    "env",
    [
        {"SURPLUS_ALPHA": "0"},
        {"SURPLUS_ALPHA": "1.5"},
        {"LATE_EPSILON": "1"},
        {"CAPACITY_BETA": "-0.3"},
        {"TOTAL_COST_CAP": "-1"},
        {"SURPLUS_ALPHA": "sesenta"},
    ],
)
def test_environment_variables_are_validated(monkeypatch, env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        _settings()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://proyecto.supabase.co", "https://proyecto.supabase.co"),
        ("https://proyecto.supabase.co/", "https://proyecto.supabase.co"),
        ("  https://proyecto.supabase.co  ", "https://proyecto.supabase.co"),
        ("http://localhost:54321", "http://localhost:54321"),
        ("http://127.0.0.1:54321", "http://127.0.0.1:54321"),
        ("", None),
        ("   ", None),
        (None, None),
    ],
)
def test_supabase_url_is_normalized(value, expected):
    assert _settings(supabase_url=value).supabase_url == expected


@pytest.mark.parametrize(
    "value",
    [
        "proyecto.supabase.co",
        "ftp://proyecto.supabase.co",
        "http://proyecto.supabase.co",  # sin TLS fuera de local
        "https://",
        "https://usuario:clave@proyecto.supabase.co",
        "https://proyecto.supabase.co?x=1",
        "javascript:alert(1)",
        "<project-id>",
    ],
)
def test_invalid_supabase_url_is_rejected(value):
    with pytest.raises(ValidationError, match="SUPABASE_URL"):
        _settings(supabase_url=value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("http://localhost:5173", "http://localhost:5173"),
        ("http://localhost:5173/", "http://localhost:5173"),
        ("https://uwuntu.example", "https://uwuntu.example"),
        (
            "https://a.example/, https://b.example:8443",
            "https://a.example,https://b.example:8443",
        ),
        ("https://a.example,https://a.example/", "https://a.example"),
    ],
)
def test_frontend_origin_is_normalized(value, expected):
    assert _settings(frontend_origin=value).frontend_origin == expected


def test_frontend_origins_lists_each_origin():
    settings = _settings(frontend_origin="https://a.example, https://b.example")
    assert settings.frontend_origins == ["https://a.example", "https://b.example"]


@pytest.mark.parametrize(
    "value",
    [
        "*",
        "",
        "localhost:5173",
        "http://localhost:5173/app",
        "https://uwuntu.example?x=1",
        "http://localhost:puerto",
        "ws://localhost:5173",
        "null",
        "https://a.example,",
        "https://a.example,*",
        "https://a.example,https://b.example/app",
    ],
)
def test_invalid_frontend_origin_is_rejected(value):
    with pytest.raises(ValidationError, match="FRONTEND_ORIGIN"):
        _settings(frontend_origin=value)


def test_policy_defaults_match_the_domain_constants():
    """Los umbrales de negocio por defecto son los mismos que las constantes del motor."""
    policy = _settings().policy
    assert (policy.amber_p_late, policy.red_p_late) == (0.15, 0.40)
    assert policy.campaign_floor == planning.CAMPAIGN_FLOOR
    assert policy.very_high_risk == planning.VERY_HIGH_RISK
    assert policy.campaign_min_share == planning.COMMERCIAL_SHARE
    assert policy.visit_pressure == collection.VISIT_PRESSURE
    assert policy.visit_shortfall == collection.VISIT_SHORTFALL


def test_policy_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("POLICY_RED_P_LATE", "0.5")
    monkeypatch.setenv("POLICY_CAMPAIGN_FLOOR", "0.9")
    policy = _settings().policy
    assert (policy.red_p_late, policy.campaign_floor) == (0.5, 0.9)


@pytest.mark.parametrize(("amber", "red"), [(0.4, 0.4), (0.5, 0.3)])
def test_red_threshold_must_exceed_amber(amber, red):
    with pytest.raises(ValidationError, match="POLICY_RED_P_LATE"):
        _settings(policy_amber_p_late=amber, policy_red_p_late=red)


@pytest.mark.parametrize(
    "env",
    [
        {"POLICY_RED_P_LATE": "0.10"},  # bajo el ámbar por defecto (0.15)
        {"POLICY_AMBER_P_LATE": "0"},
        {"POLICY_RED_P_LATE": "1"},
        {"POLICY_CAMPAIGN_FLOOR": "1.2"},
        {"POLICY_VERY_HIGH_RISK": "-0.1"},
        {"POLICY_CAMPAIGN_MIN_SHARE": "0"},
        {"POLICY_VISIT_PRESSURE": "1.5"},
        {"POLICY_VISIT_SHORTFALL": "veinte"},
    ],
)
def test_policy_environment_variables_are_validated(monkeypatch, env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        _settings()
