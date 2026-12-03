from datetime import date

import pandas as pd
import pytest

from scripts.icen import (
    NinoEvent,
    base_probabilities,
    classify_summers,
    icen_magnitude,
    parse_events,
    parse_icen,
    summer_months,
)

EVENTS_PAGE = """
<h3>El Niño Costero</h3><table>
<tr><td>Año inicial</td><td>Mes inicial</td><td>Año final</td><td>Mes final</td></tr>
<tr><td>1997</td><td>4</td><td>1998</td><td>8</td><td>17</td><td>Extraordinario</td></tr>
<tr><td>2017</td><td>1</td><td>2017</td><td>4</td><td>4</td><td>Moderado</td></tr>
<tr><td>2026</td><td>3</td><td>202?</td><td></td><td></td><td>Extraordinario</td></tr>
</table>
<h3>La Niña Costera</h3><table>
<tr><td>2017</td><td>10</td><td>2018</td><td>5</td><td>8</td><td>Fuerte</td></tr>
</table>
"""


def _icen(values: dict[str, float], start: str = "1995-01", end: str = "1999-12") -> pd.Series:
    """ICEN neutro (0.0) salvo los meses indicados ('AAAA-MM')."""
    months = [d.date() for d in pd.date_range(f"{start}-01", f"{end}-01", freq="MS")]
    s = pd.Series(0.0, index=months)
    for month, value in values.items():
        y, m = (int(x) for x in month.split("-"))
        s[date(y, m, 1)] = value
    return s


def test_parse_icen_skips_comments():
    text = "% Índice Costero El Niño\n% yy mm ICEN\n1950   1   -0.75\n1950   2   -1.07\n"
    s = parse_icen(text)
    assert s.to_dict() == {date(1950, 1, 1): -0.75, date(1950, 2, 1): -1.07}


def test_parse_events_only_el_nino_with_ongoing_event():
    events = parse_events(EVENTS_PAGE)
    assert events == [
        NinoEvent(date(1997, 4, 1), date(1998, 8, 1), "extraordinary"),
        NinoEvent(date(2017, 1, 1), date(2017, 4, 1), "moderate"),
        NinoEvent(date(2026, 3, 1), None, "extraordinary"),
    ]


def test_parse_events_fails_if_page_changes():
    with pytest.raises(ValueError, match="formato"):
        parse_events("<html>otra página</html>")


@pytest.mark.parametrize(
    ("value", "magnitude"),
    [
        (0.39, "neutral"),
        (0.4, "weak"),
        (1.0, "moderate"),
        (1.69, "moderate"),
        (1.7, "strong"),
        (3.0, "extraordinary"),
        (-2.0, "neutral"),
    ],
)
def test_icen_magnitude_thresholds(value, magnitude):
    assert icen_magnitude(value) == magnitude


def test_summer_runs_from_december_of_previous_year_to_april():
    assert summer_months(1998) == [
        date(1997, 12, 1),
        date(1998, 1, 1),
        date(1998, 2, 1),
        date(1998, 3, 1),
        date(1998, 4, 1),
    ]


def test_classification_uses_official_event_capped_by_summer_icen():
    events = [NinoEvent(date(1997, 4, 1), date(1998, 8, 1), "extraordinary")]
    icen = _icen({"1997-04": 0.9, "1997-12": 3.5, "1998-02": 4.0, "1996-02": 2.5})
    summers = classify_summers(icen, events).set_index("summer")

    # 1996: ICEN alto pero sin evento oficial → normal
    assert summers.loc[1996, "scenario"] == "normal"
    # 1997: el evento recién empieza en abril, con ICEN débil → no es extraordinario
    assert summers.loc[1997, "magnitude"] == "weak"
    assert summers.loc[1997, "scenario"] == "heavy_rains"
    # 1998: evento extraordinario y ICEN extraordinario en el verano
    assert summers.loc[1998, "scenario"] == "extreme_nino"
    assert summers.loc[1998, "max_icen"] == 4.0


def test_summer_never_exceeds_official_magnitude():
    events = [NinoEvent(date(2017, 1, 1), date(2017, 4, 1), "moderate")]
    icen = _icen({"2017-03": 3.2}, start="2015-01", end="2018-12")
    summers = classify_summers(icen, events).set_index("summer")
    assert summers.loc[2017, "magnitude"] == "moderate"


def test_only_complete_summers_are_counted():
    icen = _icen({}, start="1995-01", end="1999-02")  # el verano de 1999 está incompleto
    summers = classify_summers(icen, [])
    assert summers["summer"].tolist() == [1996, 1997, 1998]


def test_base_probabilities_sum_to_one_with_every_scenario():
    events = [NinoEvent(date(1997, 4, 1), date(1998, 8, 1), "extraordinary")]
    icen = _icen({"1997-04": 0.9, "1998-02": 4.0})
    probs = base_probabilities(classify_summers(icen, events), date(2026, 12, 3))
    assert probs["scenario"].tolist() == ["normal", "heavy_rains", "strong_nino", "extreme_nino"]
    assert sum(probs["probability"].tolist()) == pytest.approx(1.0)
    assert dict(zip(probs["scenario"], probs["n_summers"], strict=True))["strong_nino"] == 0
