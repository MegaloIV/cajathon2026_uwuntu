"""Quita nombres propios y documentos de un texto antes de enviarlo al LLM.

Regla 7 de AGENTS.md: el LLM nunca recibe nombres, DNI ni RUC. Se reemplazan por marcas
(`[nombre]`, `[DNI]`, `[RUC]`, `[teléfono]`, `[correo]`, `[documento]`) para que la
conversación se siga entendiendo. Los montos en soles no se tocan.

Supuestos: los nombres se detectan por el contexto en que aparecen (`me llamo`, `señora`,
`mi esposo`, `hola`, etiquetas de quién habla como `Rosa:`) y después se borran todas sus
apariciones en el texto. Un número suelto de 8 dígitos se trata como DNI, aunque fuera un
monto: es preferible perder el dato a enviar un documento.
"""

import re

NAME_MARK = "[nombre]"

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# Número que sigue a la palabra DNI, RUC, carné de extranjería o pasaporte, aunque tenga
# espacios, puntos o guiones entre los dígitos.
_DOCUMENT_WITH_KEYWORD = re.compile(
    # (?<!\[): las marcas [DNI] y [RUC] que ya se pusieron no cuentan como palabra clave.
    r"(?<!\[)\b(?P<kind>dni|d\.n\.i\.?|ruc|r\.u\.c\.?|carn[eé]t?\s+de\s+extranjer[ií]a|pasaporte)"
    r"(?P<between>[^\d\n]{0,15}?)"
    r"(?P<number>\d[\d \t.-]{4,}\d)",
    re.IGNORECASE,
)

# Celulares de Perú: 9 dígitos que empiezan con 9, con o sin +51 y con o sin separadores.
_MOBILE = re.compile(r"(?<![\d+])(?:\+?51[ \t-]?)?9\d{2}[ \t-]?\d{3}[ \t-]?\d{3}(?!\d)")
# RUC: 11 dígitos que empiezan con 10, 15, 17 o 20.
_RUC = re.compile(r"(?<!\d)(?:10|15|17|20)\d{9}(?!\d)")
# DNI: 8 dígitos seguidos.
_DNI = re.compile(r"(?<!\d)\d{8}(?!\d)")
# Teléfonos fijos con código de ciudad: "(044) 234567", "044-234567", "01 2345678".
_LANDLINE = re.compile(r"(?<!\d)(?:\(0\d{1,2}\)[ \t-]?|0\d{1,2}[ \t-]?)\d{6,7}(?!\d)")

# Palabras con mayúscula que no son nombres de personas.
_NOT_NAMES = (
    "Asesor|Asesora|Cliente|Analista|Caja|Nota|Giro|Zona|Ventas|Gastos|Ingresos|Resumen|"
    "Pregunta|Respuesta|Observación|Observaciones|Fecha|Señor|Señora|Señorita|Don|Doña|"
    "Enero|Febrero|Marzo|Abril|Mayo|Junio|Julio|Agosto|Septiembre|Setiembre|Octubre|"
    "Noviembre|Diciembre|Lunes|Martes|Miércoles|Jueves|Viernes|Sábado|Domingo|Navidad"
)
_NAME_WORD = rf"(?!(?:{_NOT_NAMES})\b)[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
_FULL_NAME = (
    rf"{_NAME_WORD}(?:[ \t]+(?:del[ \t]+|de[ \t]+(?:la[ \t]+|los[ \t]+)?)?{_NAME_WORD}){{0,3}}"
)
_CONNECTORS = frozenset({"de", "del", "la", "los"})

_RELATIVES = (
    "esposo|esposa|marido|mujer|pareja|conviviente|hijo|hija|hermano|hermana|papá|mamá|"
    "padre|madre|socio|socia|cuñado|cuñada|suegro|suegra|compadre|comadre|yerno|nuera|"
    "sobrino|sobrina|tío|tía|primo|prima|vecino|vecina|abuelo|abuela"
)
_NAME_TRIGGERS = (
    r"me\s+llamo|mi\s+nombre\s+es|se\s+llama|llamad[oa]|soy|a\s+nombre\s+de|"
    r"señora|señorita|señor|sra\.?|srta\.?|sr\.?|doña|don|"
    r"hola|buen[oa]s\s+(?:días|tardes|noches)|gracias|"
    rf"(?:mi|su|tu)\s+(?:{_RELATIVES})"
)
# El disparador no distingue mayúsculas; el nombre sí debe empezar con mayúscula.
_NAME_AFTER_TRIGGER = re.compile(
    rf"(?P<trigger>\b(?i:{_NAME_TRIGGERS})[ \t]*,?[ \t]+)(?P<name>{_FULL_NAME})"
)
# Etiqueta de quién habla al inicio de una línea: "Rosa Quispe: ...", "Sra. Rosa: ...".
_SPEAKER_LABEL = re.compile(
    rf"^(?P<indent>[ \t]*)(?:(?i:sra\.?|srta\.?|sr\.?|señora|señor|doña|don)[ \t]+)?"
    rf"(?P<name>{_NAME_WORD}(?:[ \t]+{_NAME_WORD}){{0,2}})[ \t]*:",
    re.MULTILINE,
)
_REPEATED_NAME_MARK = re.compile(rf"{re.escape(NAME_MARK)}(?:[ \t]+{re.escape(NAME_MARK)})+")


def anonymize(text: str) -> str:
    """Reemplaza nombres, DNI, RUC, teléfonos y correos por marcas."""
    text = _EMAIL.sub("[correo]", text)
    text = _DOCUMENT_WITH_KEYWORD.sub(_mask_document, text)
    text = _MOBILE.sub("[teléfono]", text)
    text = _RUC.sub("[RUC]", text)
    text = _DNI.sub("[DNI]", text)
    text = _LANDLINE.sub("[teléfono]", text)
    return _remove_names(text)


def _mask_document(match: re.Match[str]) -> str:
    kind = match["kind"].lower().replace(".", "")
    mark = {"dni": "[DNI]", "ruc": "[RUC]"}.get(kind, "[documento]")
    return f"{match['kind']}{match['between']}{mark}"


def _remove_names(text: str) -> str:
    """Borra los nombres detectados por contexto y todas sus otras apariciones."""
    names: set[str] = set()

    def after_trigger(match: re.Match[str]) -> str:
        names.update(_name_words(match["name"]))
        return f"{match['trigger']}{NAME_MARK}"

    def speaker_label(match: re.Match[str]) -> str:
        names.update(_name_words(match["name"]))
        return f"{match['indent']}{NAME_MARK}:"

    text = _NAME_AFTER_TRIGGER.sub(after_trigger, text)
    text = _SPEAKER_LABEL.sub(speaker_label, text)
    # Primero los más largos, por si un nombre contiene a otro.
    for word in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", NAME_MARK, text)
    return _REPEATED_NAME_MARK.sub(NAME_MARK, text)


def _name_words(name: str) -> list[str]:
    return [w for w in name.split() if w not in _CONNECTORS and len(w) > 1]
