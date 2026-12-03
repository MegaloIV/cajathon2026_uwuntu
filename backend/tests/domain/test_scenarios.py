import pytest

from app.domain.contract import SCENARIOS
from app.domain.scenarios import scenario_probabilities

NINO = ("strong_nino", "extreme_nino")


@pytest.mark.parametrize("status", ["inactive", "watch", "alert"])
def test_sums_to_one_and_covers_all_scenarios(ctx, status):
    probs = scenario_probabilities(status, ctx)
    assert set(probs) == set(SCENARIOS)
    assert sum(probs.values()) == pytest.approx(1.0)
    assert all(0 <= p <= 1 for p in probs.values())


def test_without_adjustment_returns_base(ctx):
    probs = scenario_probabilities("inactive", ctx)
    for sc in SCENARIOS:
        assert probs[sc] == pytest.approx(ctx.base_probabilities[sc])


def test_alert_raises_nino(ctx):
    base = scenario_probabilities("inactive", ctx)
    alert = scenario_probabilities("alert", ctx)
    for sc in NINO:
        assert alert[sc] > base[sc]
    assert alert["normal"] < base["normal"]


def test_unknown_status(ctx):
    with pytest.raises(ValueError):
        scenario_probabilities("emergencia", ctx)  # type: ignore[arg-type]
