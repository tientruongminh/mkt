"""Code checks on written text: citations must exist, numbers must come from the cited sources or a
written calculation, and arithmetic shown to the reader must be right.

Every change is logged, so the report's audit file says what was removed or relabelled and why.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

REF = re.compile(r"\[(\d{1,3})\]")
# 1.179 | 1,179 | 15,3 | 15.3 | 868 | 2.700 | 26% ; keeps the digits together with their separators
NUMBER = re.compile(r"(?<![\w/])[-−+]?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|(?<![\w/])[-−+]?\d+(?:[.,]\d+)?")
DATE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}[-–]\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
PERIOD = re.compile(r"\b(?:Q[1-4]|H[12]|[1-9]T|1[0-2]T|FY)\s?/?\s?(?:20)?\d{2,4}\b", re.I)


def refs_in(text: str) -> set[int]:
    return {int(n) for n in REF.findall(text or "")}


def strip_bad_refs(text: str, known: set[int]) -> str:
    cleaned = REF.sub(lambda m: m.group(0) if int(m.group(1)) in known else "", text or "")
    return re.sub(r"\s{2,}", " ", cleaned).strip()


def _readings(token: str) -> set[float]:
    """Every value a written number can mean (Vietnamese or English separators)."""
    token = token.replace("−", "-").lstrip("+")
    out = set()
    if re.fullmatch(r"-?\d+", token):
        return {float(token)}
    vi = token.replace(".", "").replace(",", ".")       # 1.179,5 -> 1179.5 ; 15,3 -> 15.3
    en = token.replace(",", "")                          # 1,179.5 -> 1179.5 ; 15.3 -> 15.3
    for text in (vi, en):
        try:
            out.add(float(text))
        except ValueError:
            pass
    return out


def numbers_in(text: str) -> list[tuple[str, set[float]]]:
    """Numbers a reader would take as data (not dates, periods, years, refs or small counts)."""
    text = REF.sub(" ", text or "")
    text = DATE.sub(" ", text)
    text = PERIOD.sub(" ", text)
    found = []
    for token in NUMBER.findall(text):
        values = _readings(token)
        if not values:
            continue
        if all(2000 <= abs(v) <= 2100 and v == int(v) for v in values):
            continue                                     # a year
        if all(abs(v) <= 12 and v == int(v) for v in values):
            continue                                     # small counts and ordinals ("3 việc", "quý 4")
        found.append((token, values))
    return found


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.051, abs(b) * 0.005)


class Support:
    """The set of numbers that appear in a body of source text."""

    def __init__(self, text: str) -> None:
        self.values: list[float] = []
        for _, values in numbers_in(text):
            self.values.extend(values)
        for token in NUMBER.findall(REF.sub(" ", text or "")):
            self.values.extend(_readings(token))

    def has(self, values: set[float]) -> bool:
        return any(_close(v, s) or _close(-v, s) for v in values for s in self.values)

    def unsupported(self, text: str, extra: Iterable[float] = ()) -> list[str]:
        allowed = list(extra)
        return [token for token, values in numbers_in(text)
                if not self.has(values) and not any(_close(v, a) for v in values for a in allowed)]


_OPS = {"−": "-", "–": "-", "×": "*", "x": "*", "÷": "/", ":": "/"}


def calc_results(calc: str) -> tuple[list[float], list[str]]:
    """Values a calculation line produces, and the steps that do not add up.

    Accepts lines such as '1.179 − 311 = 868 tỷ; tiến độ 311 ÷ 1.179 = 26%'.
    A step ending in % is read as a ratio times 100.
    """
    results, wrong = [], []
    for step in re.split(r"[;\n]", calc or ""):
        if "=" not in step:
            continue
        left, right = step.rsplit("=", 1)
        right_numbers = NUMBER.findall(right)
        if not right_numbers:
            continue
        stated = min(_readings(right_numbers[0]) or {0.0})
        expression = left
        for symbol, op in _OPS.items():
            expression = expression.replace(symbol, op)
        tokens = re.findall(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?|[-+*/()]", expression)
        if not tokens or not any(t[0].isdigit() for t in tokens):
            continue
        candidates = []
        for vi_style in (True, False):
            parts = []
            for token in tokens:
                if token[0].isdigit():
                    value = token.replace(".", "").replace(",", ".") if vi_style else token.replace(",", "")
                    parts.append(value)
                else:
                    parts.append(token)
            try:
                value = eval("".join(parts), {"__builtins__": {}}, {})   # digits and + - * / ( ) only
            except Exception:
                continue
            candidates += [value, value * 100]
        percent = "%" in right[:right.find(right_numbers[0]) + len(right_numbers[0]) + 2]
        ok = any(_close(c, stated) or (abs(stated) >= 1 and abs(c - stated) <= max(1.0, abs(stated) * 0.02))
                 for c in candidates if isinstance(c, (int, float)))
        if ok:
            results.append(stated)
        elif candidates:
            wrong.append(step.strip() + (" (tỷ lệ)" if percent else ""))
    return results, wrong


class Audit:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def note(self, where: str, action: str, detail: str) -> None:
        self.events.append({"where": where, "action": action, "detail": detail[:300]})

    def count(self, action: str) -> int:
        return sum(event["action"] == action for event in self.events)
