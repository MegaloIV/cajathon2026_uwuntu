from app.agent.template import explain, month_name, soles

INSTALLMENTS = [("2027-01", 1200.0), ("2027-02", 900.0), ("2027-03", 1500.0)]


def test_plan_b_is_offered_and_the_client_decides():
    text = explain("seasonal_plan_b", INSTALLMENTS, [], False, ["2027-02"])
    assert "te ofrecerá el plan B" in text
    assert "Tú decides si lo aceptas" in text
    assert "se activa" not in text


def test_partial_grace_pays_only_interest():
    text = explain("seasonal", INSTALLMENTS, ["2027-01", "2027-02"], True, [])
    assert "pagas solo los intereses" in text


def test_spanish_formats():
    assert month_name("2027-03") == "marzo de 2027"
    assert soles(1480.2) == "S/ 1,480.20"
