"""Pure scoring functions: no store, no model, so they can be tested on plain dicts."""

from __future__ import annotations

import re
import unicodedata

from mi.reference.entities import folded

_SAME = {**dict.fromkeys("‘’‚‛′´`", "'"),
         **dict.fromkeys("“”„‟″", '"'),
         **dict.fromkeys("‐‑‒–—―−", "-")}
_STOP = {"cua", "cac", "nhung", "trong", "voi", "cho", "nam", "the", "and", "for", "with", "from", "that",
         "this", "duoc", "khong", "mot", "theo", "tren", "tai", "den", "nay", "con", "van", "hon", "sau"}


def normalise(text: str) -> str:
    """Text without quote-mark, dash, soft-hyphen, line-break hyphen or spacing differences."""
    text = unicodedata.normalize("NFKC", text or "").replace("­", "")
    text = "".join(_SAME.get(ch, ch) for ch in text)
    text = re.sub(r"-[ \t]*[\r\n]\s*", "", text)
    return " ".join(text.split())


def words(text: str) -> list[str]:
    return re.findall(r"\w+", folded(text or ""))


def keywords(text: str, limit: int = 6) -> list[str]:
    """Distinctive folded words of a headline, for a loose topic match."""
    found = [w for w in words(text) if (len(w) >= 3 or w.isdigit()) and w not in _STOP]
    return list(dict.fromkeys(found))[:limit]


def overlap(a: str, b: str) -> float:
    """Share of the shorter text's words that also occur in the other text."""
    left, right = set(words(a)), set(words(b))
    if not left or not right:
        return 0.0
    return len(left & right) / min(len(left), len(right))


def pr(true_positive: int, predicted: int, expected: int) -> dict:
    return {"tp": true_positive, "predicted": predicted, "expected": expected,
            "precision": round(true_positive / predicted, 3) if predicted else None,
            "recall": round(true_positive / expected, 3) if expected else None}


def companies(pairs: list[tuple[set, set]]) -> dict:
    """Micro P/R over (document, company) pairs; each pair is (predicted ids, labelled ids)."""
    return pr(sum(len(p & e) for p, e in pairs), sum(len(p) for p, _ in pairs), sum(len(e) for _, e in pairs))


def relevance(pairs: list[tuple[bool, bool]]) -> dict:
    """P/R of 'accepted' against 'relevant'; each pair is (predicted, labelled)."""
    return pr(sum(p and e for p, e in pairs), sum(p for p, _ in pairs), sum(e for _, e in pairs))


def same_date(predicted: str | None, expected: str | None) -> bool:
    """Equal to the label's precision: a month label (YYYY-MM) matches any day of that month."""
    if not predicted or not expected:
        return predicted == expected
    size = 7 if len(expected) == 7 else 10
    return predicted[:size] == expected[:size]


def _number(raw) -> str:
    return re.sub(r"[^\d]", "", str(raw or ""))


def same_value(predicted: dict, expected: dict, tolerance: float) -> bool:
    a, b = predicted.get("value"), expected.get("value")
    if a is not None and b is not None:
        return abs(a - b) <= tolerance * max(abs(a), abs(b), 1e-12)
    raw = _number(expected.get("raw_value"))
    return bool(raw) and raw == _number(predicted.get("raw_value"))


def figure_matches(predicted: dict, expected: dict, tolerance: float) -> bool:
    """Same company, indicator, period (when the label gives one) and value."""
    return (predicted.get("company_id") == expected.get("company_id")
            and predicted.get("metric") == expected.get("metric")
            and (not expected.get("period_end") or predicted.get("period_end") == expected["period_end"])
            and same_value(predicted, expected, tolerance))


def match_one_to_one(predicted: list, expected: list, matches) -> int:
    """Greedy one-to-one matching; returns the number of matched labels."""
    used, hits = set(), 0
    for label in expected:
        for index, row in enumerate(predicted):
            if index not in used and matches(row, label):
                used.add(index)
                hits += 1
                break
    return hits


def insight_matches(predicted: dict, expected: dict, quote_overlap: float, keyword_hit: float) -> bool:
    """Same company, and an overlapping quote or most of the label's keywords in the card."""
    if predicted.get("company_id") != expected.get("company_id"):
        return False
    quote = (predicted.get("source") or {}).get("quote") or predicted.get("quote") or ""
    if expected.get("quote") and overlap(quote, expected["quote"]) >= quote_overlap:
        return True
    wanted = expected.get("keywords") or keywords(expected.get("headline") or "")
    if not wanted:
        return False
    card = set(words(" ".join(filter(None, [predicted.get("headline"), predicted.get("summary")]))))
    return sum(word in card for word in wanted) / len(wanted) >= keyword_hit


class QuoteIndex:
    """Normalised text of one document's chunks, to check that a labelled quote survived extraction."""

    def __init__(self, texts: list[str]) -> None:
        self.text = "\n".join(normalise(text) for text in texts)
        self.joined = self.text.replace("- ", "")

    def __contains__(self, quote: str) -> bool:
        needle = normalise(quote)
        return bool(needle) and (needle in self.text or needle.replace("- ", "") in self.joined)
