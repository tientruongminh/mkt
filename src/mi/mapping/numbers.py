"""Parse disclosed number tokens and units without calculating new observations."""

import re
from decimal import Decimal

from mi.reference.entities import folded

NUMBER = r"[+\-−]?(?:\d{1,3}(?:[ .,'’]\d{3})+|\d+)(?:[.,]\d+)?"
RANGE = re.compile(rf"({NUMBER})\s*(?:–|—|-|to|đến)\s*({NUMBER})", re.I)
NUMBER_TOKEN = re.compile(NUMBER)

UNITS = {
    "%": ("%", 1),
    "vnd billion": ("VND bn", 1),
    "vnd bn": ("VND bn", 1),
    "billion vnd": ("VND bn", 1),
    "ty dong": ("VND bn", 1),
    "ty vnd": ("VND bn", 1),
    "vnd trillion": ("VND bn", 1000),
    "vnd tn": ("VND bn", 1000),
    "trillion vnd": ("VND bn", 1000),
    "nghin ty dong": ("VND bn", 1000),
    "vnd million": ("VND bn", Decimal("0.001")),
    "million vnd": ("VND bn", Decimal("0.001")),
    "trieu vnd": ("VND bn", Decimal("0.001")),
    "trieu dong": ("VND bn", Decimal("0.001")),
    "vnd": ("VND bn", Decimal("0.000000001")),
    "dong": ("VND bn", Decimal("0.000000001")),
    "million customers": ("count", 1000000),
}

QUALIFIERS = {
    ">=": "at_least", "≥": "at_least", "<=": "at_most", "≤": "at_most",
    ">": "over", "<": "below", "~": "nearly", "≈": "nearly",
    "more than": "over", "over": "over", "surpassed": "over", "hon": "over",
    "less than": "below", "under": "below", "duoi": "below",
    "approximately": "nearly", "nearly": "nearly", "around": "nearly",
    "gan": "nearly", "khoang": "nearly", "it nhat": "at_least", "at least": "at_least",
    "at most": "at_most", "up to": "at_most", "toi da": "at_most",
}


def decimal(text, language):
    number = text.replace("−", "-").replace("’", "'")
    number = re.sub(r"[ ']", "", number)
    if language and language.split("-")[0].lower() in {"vi", "en"}:
        vi = language.split("-")[0].lower() == "vi"
        group, point = (".", ",") if vi else (",", ".")
        whole, separator, fraction = number.partition(point)
        if group in whole:
            grouping = rf"[+-]?\d{{1,3}}(?:{re.escape(group)}\d{{3}})+"
            if not re.fullmatch(grouping, whole):
                raise ValueError("invalid digit grouping")
        number = whole.replace(group, "") + ("." + fraction if separator else "")
    elif "," in number or "." in number:
        raise ValueError("number locale unresolved")
    if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", number):
        raise ValueError("invalid number token")
    return Decimal(number)


def parse(raw, raw_unit, language):
    # Match the full token before trying a range so a minus sign stays a sign.
    match = None if NUMBER_TOKEN.fullmatch(raw) else RANGE.fullmatch(raw)
    parts = match.groups() if match else (raw,)
    unit, scale = UNITS.get(folded(raw_unit), (None, None))
    if scale is None:
        raise ValueError("unit unresolved")
    values = [float(decimal(part, language) * scale) for part in parts]
    if len(values) == 2 and values[0] > values[1]:
        raise ValueError("range endpoints out of order")
    return values[0], unit, values[1] if len(values) == 2 else None
