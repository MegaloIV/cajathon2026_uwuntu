import pytest

from app.agent.anonymize import anonymize

CONVERSATION = """\
Asesor: Buenos días, señora Rosa Quispe Flores. ¿Me confirma su DNI?
Rosa: Sí, mi DNI es 45 678 912 y mi RUC 10456789123. Mi celular es 987 654 321 \
y mi correo rosa.quispe@gmail.com.
Asesor: ¿Su esposo trabaja?
Rosa: Mi esposo Pedro tiene una bodega, gana S/ 900 al mes. Yo vendo 6000 al mes y en \
diciembre 12,000. Pago S/ 300 a Mibanco."""


def test_conversation_keeps_no_names_or_documents():
    text = anonymize(CONVERSATION)
    for secret in ("Rosa", "Quispe", "Flores", "Pedro", "45 678 912", "10456789123"):
        assert secret not in text
    for secret in ("987 654 321", "rosa.quispe", "gmail"):
        assert secret not in text


def test_conversation_keeps_amounts_and_who_speaks():
    text = anonymize(CONVERSATION)
    for kept in ("S/ 900", "6000", "12,000", "S/ 300", "Mibanco", "diciembre", "Asesor:"):
        assert kept in text
    assert "mi DNI es [DNI]" in text
    assert "mi RUC [RUC]" in text


@pytest.mark.parametrize(
    ("text", "secret", "mark"),
    [
        ("Mi documento: 41234567, ya se lo di.", "41234567", "[DNI]"),
        ("La empresa tiene el 20123456789 registrado.", "20123456789", "[RUC]"),
        ("RUC 15123456789", "15123456789", "[RUC]"),
        ("RUC: 10-45678912-3", "45678912", "[RUC]"),
        ("Llámeme al +51 912345678 en la tarde.", "912345678", "[teléfono]"),
        ("El fijo es (044) 234567.", "234567", "[teléfono]"),
        ("Escríbame a juan.perez+caja@hotmail.com", "juan.perez", "[correo]"),
    ],
)
def test_documents_and_contacts_are_masked(text, secret, mark):
    result = anonymize(text)
    assert secret not in result
    assert mark in result


@pytest.mark.parametrize(
    "text",
    [
        "Me llamo Juan Carlos de la Cruz y vendo palta. Juan Carlos siembra en enero.",
        "Juan Carlos: vendo palta.\nAsesor: ¿desde cuándo, Juan Carlos?",
        "Hola Juan Carlos, ¿cómo va la palta?",
        "Le compro a don Juan Carlos y a mi compadre Cruz.",
    ],
)
def test_names_are_masked_everywhere(text):
    result = anonymize(text)
    assert "Juan" not in result
    assert "Carlos" not in result
    assert "[nombre]" in result


def test_eleven_digits_that_are_not_a_ruc_are_kept():
    assert anonymize("Código 12345678901") == "Código 12345678901"


def test_months_places_and_the_caja_are_not_names():
    text = "Hola, en Enero vendo más. Hola Caja Trujillo. Cliente: en Navidad también."
    assert anonymize(text) == text


@pytest.mark.parametrize(
    "text",
    [
        "steven gana 4000 soles al mes. está pagando 300 mensual en bcp. Steven quiere 6k.",
        "Nota de la visita.\nsteven vende pan desde hace años; steven paga puntual.",
    ],
)
def test_names_in_quick_notes_are_masked_even_in_lowercase(text):
    result = anonymize(text)
    assert "steven" not in result.lower()
    assert "[nombre]" in result


def test_quick_notes_keep_common_words_that_open_a_sentence():
    text = (
        "diario vende 200 soles. semanal gana 900. Panadería tiene 3 hornos. cliente paga "
        "300 en bcp. esposa gana 500. siempre vende más en julio."
    )
    assert anonymize(text) == text
