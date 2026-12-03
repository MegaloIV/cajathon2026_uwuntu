"""Entradas mal formadas en los parsers puros del ETL (sin internet).

Los casos marcados `xfail(strict=True)` son fallas conocidas que no se corrigieron aquí
(`scripts/` quedó fuera de este cambio): cuando alguien las arregle, el test pasará y
pytest avisará para quitar la marca.
"""

import math

import pytest

from scripts.bcrp_sectors import parse_json, parse_period, parse_response, parse_value
from scripts.enfen_bulletins import parse_header, parse_issued_on, parse_status
from scripts.icen import parse_events, parse_icen
from scripts.sunat_registry import parse_line


@pytest.mark.parametrize(
    "text",
    ["", "% solo comentarios\n%", "2020 1", "2020 13 0.5", "año mes valor", "2020 1 0.5 extra"],
)
def test_malformed_icen_file_raises_value_error(text):
    with pytest.raises(ValueError):
        parse_icen(text)


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
@pytest.mark.xfail(strict=True, reason="parse_icen acepta NaN e infinitos como valores del ICEN")
def test_icen_rejects_non_finite_values(value):
    with pytest.raises(ValueError):
        parse_icen(f"2020 1 {value}")


@pytest.mark.xfail(strict=True, reason="parse_icen sobrescribe en silencio un mes repetido")
def test_icen_rejects_repeated_months():
    with pytest.raises(ValueError):
        parse_icen("2020 1 0.5\n2020 1 3.0")


@pytest.mark.parametrize("page", ["", "<html></html>", "El Niño Costero sin tabla La Niña Costera"])
def test_events_page_without_table_raises_value_error(page):
    with pytest.raises(ValueError):
        parse_events(page)


@pytest.mark.parametrize("name", ["Ene2024", "", "Ene.dosmil", "Ene.2024.1"])
def test_malformed_bcrp_period_raises_value_error(name):
    with pytest.raises(ValueError):
        parse_period(name)


@pytest.mark.xfail(strict=True, reason="un mes desconocido da KeyError, no ValueError")
def test_unknown_bcrp_month_raises_value_error():
    with pytest.raises(ValueError):
        parse_period("Xyz.2024")


@pytest.mark.parametrize("raw", ["n.d.", "", "1,234", "abc"])
def test_unparseable_bcrp_value_is_nan(raw):
    assert math.isnan(parse_value(raw))


@pytest.mark.xfail(strict=True, reason="parse_value acepta 'inf' como dato de BCRPData")
def test_infinite_bcrp_value_is_not_a_number():
    assert math.isnan(parse_value("inf"))


@pytest.mark.parametrize("text", ["", "<br>Warning", "{", "nul"])
def test_malformed_bcrp_json_raises_value_error(text):
    with pytest.raises(ValueError):
        parse_json(text)


@pytest.mark.parametrize("payload", [{}, {"periods": [{"name": "Ene.2024", "values": []}]}])
def test_bcrp_response_without_data_raises(payload):
    with pytest.raises((KeyError, IndexError, ValueError)):
        parse_response(payload, "PN00000MM")


@pytest.mark.parametrize("text", ["", "comunicado sin fecha", "31 febrero 2026"])
def test_bulletin_without_valid_date_raises_value_error(text):
    with pytest.raises(ValueError):
        parse_issued_on(text, 2026)


def test_bulletin_without_number_raises_value_error():
    with pytest.raises(ValueError, match="sin número"):
        parse_header("texto cualquiera", "")


def test_bulletin_without_status_raises_value_error():
    with pytest.raises(ValueError, match="sin estado"):
        parse_status("texto cualquiera")


@pytest.mark.parametrize("line", ["", "a|b", "\r\n", "|||"])
def test_incomplete_registry_line_is_skipped(line):
    assert parse_line(line) is None
