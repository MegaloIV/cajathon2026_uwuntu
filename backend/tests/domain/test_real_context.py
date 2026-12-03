"""Garantías del motor sobre una muestra reproducible de los JSON reales."""

from time import perf_counter

import numpy as np
import pytest

from app.domain.engine import generate_schedules
from scripts.validate_engine import (
    check_guarantees,
    default_parameters,
    load_fallback,
    make_request,
)


@pytest.fixture(scope="module")
def real_sample():
    try:
        data = load_fallback()
    except FileNotFoundError as exc:
        pytest.skip(str(exc))
    rng = np.random.default_rng(2026)
    businesses = sorted(b.id for b in data.business_types)
    zones = sorted(z.id for z in data.zones)
    selected_businesses = rng.choice(businesses, size=min(15, len(businesses)), replace=False)
    selected_zones = rng.choice(zones, size=min(10, len(zones)), replace=False)
    return data.context, default_parameters(), selected_businesses, selected_zones


@pytest.mark.lento
@pytest.mark.parametrize("business_index", range(15))
@pytest.mark.parametrize("zone_index", range(10))
def test_real_catalog_sample_preserves_guarantees(real_sample, business_index, zone_index):
    ctx, parameters, businesses, zones = real_sample
    if business_index >= len(businesses) or zone_index >= len(zones):
        pytest.skip("El catálogo real tiene menos de 15 giros o 10 zonas.")
    req = make_request(str(businesses[business_index]), str(zones[zone_index]), "medio")
    before = perf_counter()
    result = generate_schedules(req, "alert", ctx, parameters)
    elapsed = perf_counter() - before
    errors = check_guarantees(req, result, elapsed, ctx, parameters)
    assert not errors, f"giro={req.business_type}, zona={req.zone}, perfil=medio: {errors!r}"
