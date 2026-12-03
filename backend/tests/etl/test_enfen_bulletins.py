from datetime import date

import pytest

from scripts.enfen_bulletins import (
    CATEGORIES,
    MIN_MULTIPLIER,
    Bulletin,
    Scenario,
    average_by_summer,
    build_adjustment,
    current_bulletin,
    fallback_status,
    magnitude_from_text,
    multipliers,
    parse_bulletin,
    parse_collection,
    parse_header,
    parse_issued_on,
    parse_pdf_link,
    parse_probability_table,
    parse_status,
    scenario_probabilities,
)

ALERT_TEXT = """COMISIÓN MULTISECTORIAL ENCARGADA
DEL ESTUDIO NACIONAL DEL FENÓMENO “EL NIÑO” – ENFEN
COMUNICADO OFICIAL ENFEN N°21-2026
30 noviembre 2026
Alerta de El Niño Costero1
LA MAGNITUD EXTRAORDINARIA DE EL NIÑO COSTERO CONTINUARÍA
HASTA FEBRERO DE 2027
El calentamiento del mar persiste en gran parte del Pacífico tropical. El Niño costero (región
Niño 1+2) se extendería hasta julio de 2027, con una magnitud
extraordinaria2 hasta febrero del mismo año, para luego cambiar a fuerte hasta mayo.
"""

CENTRAL_FIRST_TEXT = """COMUNICADO OFICIAL ENFEN N° 09-2026
15 de mayo 2026
Estado del sistema de alerta: Alerta de El Niño Costero1
En el Pacífico central (región Niño 3.4) El Niño tendría una magnitud muy fuerte. Frente a
la costa, El Niño costero se prolongaría hasta febrero de 2027 con una magnitud débil.
"""

LA_NINA_TEXT = """COMUNICADO OFICIAL ENFEN N°14-2020
Estado del sistema de alerta: Alerta de La Niña Costera1
Se espera que La Niña Costera alcance una magnitud débil.
Callao, 09 de noviembre de 2020
"""

# Tablas como las devuelve pdfplumber (formato 2023: Niño 3.4 primero, Niño 1+2 después).
CENTRAL_TABLE = [
    ["Magnitud del evento\ndiciembre 2023-marzo 2024", None, None, "Probabilidad (%)", None],
    ["", "La Niña Débil", "", "", "0"],
    ["Neutro", None, None, "0", None],
    ["", "El Niño Débil", "", "", "4"],
    ["", "El Niño Moderado", "", "", "31"],
    ["", "El Niño Fuerte", "", "", "60"],
    ["", "El Niño Muy fuerte", "", "", "5"],
]
COASTAL_TABLE = [
    ["Magnitud del evento\ndiciembre 2023-marzo 2024", None, None, "Probabilidad (%)", None],
    ["", "La Niña Fuerte", "", "", "0"],
    ["", "La Niña Débil", "", "", "0"],
    ["Neutro", None, None, "5", None],
    ["", "El Niño Débil", "", "", "17"],
    ["", "El Niño Moderado", "", "", "38"],
    ["", "El Niño Fuerte", "", "", "39"],
    ["", "El Niño Extraordinario", "", "", "1"],
]
# Formato 2026: sin La Niña ni neutro.
COASTAL_TABLE_2026 = [
    ["El Niño Costero\n(diciembre 2026 - marzo 2027)", "Probabilidad de\nOcurrencia (%)"],
    ["Débil", "0"],
    ["Moderado", "7"],
    ["Fuerte", "45"],
    ["Extraordinario", "48"],
]

BASE = {"normal": 0.6, "heavy_rains": 0.3, "strong_nino": 0.06, "extreme_nino": 0.04}


def _bulletin(status, probabilities=None, summer=None, issued_on=date(2026, 1, 1), number=1):
    return Bulletin(
        number=number,
        year=issued_on.year,
        kind="official",
        issued_on=issued_on,
        status_text="",
        event=None if status == "inactive" else "el_nino",
        status=status,
        expected_magnitude=None,
        probabilities=probabilities,
        target_summer=summer,
    )


def _table(**probs: float) -> dict[str, float]:
    out: dict[str, float] = dict.fromkeys(CATEGORIES, 0.0)
    out.update(probs)
    return out


def test_header_from_text_or_gob_pe_slug():
    assert parse_header(ALERT_TEXT) == (21, 2026, "official")
    assert parse_header("COMUNICADO EXTRAORDINARIO ENFEN N°01-2025") == (1, 2025, "extraordinary")
    assert parse_header("sin encabezado", "comunicado_of_enfen-n-03-2021") == (3, 2021, "official")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("30 noviembre 2026\nAlerta", date(2026, 11, 30)),
        ("Callao, 13 de abril de 2023", date(2023, 4, 13)),
        ("14 de setiembre 2026", date(2026, 9, 14)),
        ("28 septiembre 2027", date(2026, 9, 28)),  # error de tipeo en el N.° 17-2026
    ],
)
def test_issued_on(text, expected):
    assert parse_issued_on(text, expected.year) == expected


def test_issued_on_falls_back_to_signature():
    assert parse_issued_on(LA_NINA_TEXT, 2020) == date(2020, 11, 9)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Estado del sistema de alerta: No Activo1", ("No Activo", None, "inactive")),
        (
            "Estado del sistema de alerta: Vigilancia de El Niño Costero1",
            ("Vigilancia de El Niño Costero", "el_nino", "watch"),
        ),
        (
            "Estado del sistema de alerta: Alerta de\nEl Niño costero1",
            ("Alerta de El Niño costero", "el_nino", "alert"),
        ),
        (
            "ESTADO: ALERTA DE LA NIÑA COSTERA1",
            ("ALERTA DE LA NIÑA COSTERA", "la_nina", "inactive"),
        ),
        (
            "Vigilancia de La Niña Costera1",
            ("Vigilancia de La Niña Costera", "la_nina", "inactive"),
        ),
    ],
)
def test_status_maps_to_contract_and_la_nina_is_inactive(text, expected):
    assert parse_status(f"COMUNICADO OFICIAL ENFEN N°01-2024\n{text}") == expected


def test_status_missing_fails():
    with pytest.raises(ValueError, match="estado"):
        parse_status("COMUNICADO OFICIAL ENFEN N°01-2024\nsin estado")


@pytest.mark.parametrize(
    ("text", "magnitude"),
    [
        (ALERT_TEXT, "extraordinary"),
        (CENTRAL_FIRST_TEXT, "weak"),  # se salta la frase del Pacífico central
        ("COMUNICADO OFICIAL ENFEN N°02-2024\ncondiciones cálidas débiles continúen", "weak"),
        ("COMUNICADO OFICIAL ENFEN N°05-2023\ntendría una magnitud moderada, sin", "moderate"),
        ("COMUNICADO OFICIAL ENFEN N°05-2023\nsin magnitud", None),
    ],
)
def test_magnitude_from_text(text, magnitude):
    assert magnitude_from_text(text) == magnitude


def test_probability_table_picks_coastal_region():
    parsed = parse_probability_table([CENTRAL_TABLE, COASTAL_TABLE])
    assert parsed is not None
    probs, summer = parsed
    assert summer == 2024
    assert probs["neutral"] == pytest.approx(0.05)
    assert probs["strong"] == pytest.approx(0.39)
    assert sum(probs.values()) == pytest.approx(1.0)


def test_probability_table_2026_format():
    parsed = parse_probability_table([COASTAL_TABLE_2026])
    assert parsed is not None
    probs, summer = parsed
    assert summer == 2027
    assert probs["extraordinary"] == pytest.approx(0.48)
    assert probs["neutral"] == 0.0


def test_no_coastal_table():
    assert parse_probability_table([CENTRAL_TABLE]) is None
    assert parse_probability_table([]) is None


def test_parse_bulletin_uses_table_for_magnitude():
    b = parse_bulletin(ALERT_TEXT, [COASTAL_TABLE])
    assert (b.number, b.year, b.issued_on) == (21, 2026, date(2026, 11, 30))
    assert b.status == "alert"
    assert b.expected_magnitude == "strong"  # la más probable de la tabla (39 %)
    assert b.label == "Comunicado Oficial ENFEN N.° 21-2026"


def test_inactive_bulletin_has_no_magnitude():
    b = parse_bulletin(LA_NINA_TEXT, [])
    assert b.status == "inactive"
    assert b.event == "la_nina"
    assert b.expected_magnitude is None


def test_categories_map_to_scenarios_like_icen():
    probs = scenario_probabilities(
        _table(la_nina=0.1, neutral=0.2, weak=0.3, moderate=0.2, strong=0.15, extraordinary=0.05)
    )
    assert probs == pytest.approx(
        {"normal": 0.3, "heavy_rains": 0.5, "strong_nino": 0.15, "extreme_nino": 0.05}
    )


def test_average_weights_each_summer_equally():
    bulletins = [
        _bulletin("alert", _table(strong=1.0), 2024),
        _bulletin("alert", _table(strong=1.0), 2024),
        _bulletin("alert", _table(strong=1.0), 2024),
        _bulletin("alert", _table(extraordinary=1.0), 2027),
        _bulletin("alert"),  # sin tabla: no cuenta
    ]
    probs, summers = average_by_summer(bulletins)
    assert summers == [2024, 2027]
    assert probs["strong_nino"] == pytest.approx(0.5)
    assert probs["extreme_nino"] == pytest.approx(0.5)


def test_multiplier_is_ratio_with_minimum():
    enfen: dict[Scenario, float] = {
        "normal": 0.9,
        "heavy_rains": 0.1,
        "strong_nino": 0.0,
        "extreme_nino": 0.0,
    }
    m = multipliers(enfen, BASE)
    assert m["normal"] == pytest.approx(1.5)
    assert m["heavy_rains"] == pytest.approx(1 / 3)
    assert m["strong_nino"] == m["extreme_nino"] == MIN_MULTIPLIER


def test_adjustment_table_has_every_status_and_scenario():
    bulletins = [
        _bulletin("inactive", _table(neutral=0.9, weak=0.1), 2025),
        _bulletin("alert", _table(moderate=0.5, strong=0.3, extraordinary=0.2), 2024),
    ]
    adj = build_adjustment(bulletins, BASE, date(2026, 12, 3))
    assert len(adj) == 12
    table = {
        (status, scenario): float(m)
        for status, scenario, m in zip(
            adj["status"], adj["scenario"], adj["multiplier"], strict=True
        )
    }
    assert table["alert", "extreme_nino"] == pytest.approx(0.2 / 0.04)
    assert table["inactive", "normal"] == pytest.approx(0.9 / 0.6)
    # vigilancia: promedio de las probabilidades de inactive y alert, marcado como supuesto
    assert table["watch", "heavy_rains"] == pytest.approx(((0.1 + 0.5) / 2) / 0.3)
    sources = dict(zip(adj["status"], adj["source"], strict=True))
    assert sources["watch"].startswith("supuesto")
    assert not sources["alert"].startswith("supuesto")
    assert not sources["inactive"].startswith("supuesto")


def test_current_bulletin_and_fallback_shape():
    old = _bulletin("watch", issued_on=date(2026, 1, 15), number=1)
    new = Bulletin(
        number=21,
        year=2026,
        kind="official",
        issued_on=date(2026, 11, 30),
        status_text="Alerta de El Niño Costero",
        event="el_nino",
        status="alert",
        expected_magnitude="extraordinary",
        probabilities=None,
        target_summer=None,
    )
    current = current_bulletin([new, old])
    assert current is new
    assert fallback_status(current) == {
        "status": "alert",
        "expected_magnitude": "extraordinary",
        "source": "Comunicado Oficial ENFEN N.° 21-2026",
        "issued_on": "2026-11-30",
        "changed_in_demo": False,
    }


def test_gob_pe_links():
    items = "/institucion/senamhi/informes-publicaciones"
    page = (
        f'<a href="{items}/8882391-comunicado-oficial-enfen-n-21-2026">'
        f'<a href="{items}/846960-texto-unico-tupa">'
    )
    assert parse_collection(page) == {
        "comunicado-oficial-enfen-n-21-2026": "https://www.gob.pe/institucion/senamhi/"
        "informes-publicaciones/8882391-comunicado-oficial-enfen-n-21-2026"
    }
    item = (
        '<img src="https://cdn.www.gob.pe/uploads/document/file/1/preview_a.pdf.jpg?v=1">'
        '<a href="https://cdn.www.gob.pe/uploads/document/file/2735357/Of%20N%C2%B0%2001-2022.pdf.pdf?v=16">'
    )
    assert parse_pdf_link(item) == (
        "https://cdn.www.gob.pe/uploads/document/file/2735357/Of%20N%C2%B0%2001-2022.pdf.pdf?v=16"
    )
