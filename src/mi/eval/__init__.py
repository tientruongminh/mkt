"""Quality evaluation on a fixed golden set of public documents.

    python -m mi.eval.build_golden --state-dir S [--extra-state U ...]   draft labels from current output
    python -m mi.eval [--state-dir S] [--stage extraction,validation,mapping,insights] [--include-draft]

Files live in pipeline/eval/: golden/docs (fixed bytes), golden/labels.json, golden/REVIEW.md, results/.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from mi.core.config import PROJECT_ROOT

EVAL_DIR = PROJECT_ROOT / "eval"
GOLDEN_DIR = EVAL_DIR / "golden"
LABELS = GOLDEN_DIR / "labels.json"
RESULTS_DIR = EVAL_DIR / "results"

DEFAULTS = {
    "value_tolerance": 0.005,        # relative difference accepted between two figure values
    "quote_overlap": 0.6,            # share of the shorter quote's words found in the other quote
    "keyword_hit": 0.6,              # share of a label's keywords found in a predicted card
    "distractor_age_days": 30,
}


def options(settings: dict[str, Any]) -> dict[str, Any]:
    """Eval thresholds: settings.yaml `eval:` block over the defaults above."""
    return DEFAULTS | dict(settings.get("eval") or {})


def publication_date(doc: dict, history: dict | None = None) -> str | None:
    """The date the UI would show: stored metadata, then the collector's page date, then the URL.

    A month-precision date is returned as YYYY-MM."""
    from mi.collector.published import from_url

    claimed = doc.get("claimed") or {}
    value = (doc.get("published") or claimed.get("published") or claimed.get("published_at")
             or claimed.get("publication_date") or (history or {}).get("published_at"))
    guess = from_url(doc.get("url") or claimed.get("url") or "")
    month = guess and guess["published_precision"] == "month"
    if value:
        value = str(value)[:10]
        # The collector stores a month found in the URL as its first day.
        return value[:7] if month and value == guess["published_at"][:10] else value
    if not guess:
        return None
    return guess["published_at"][:7] if month else guess["published_at"][:10]


class ReadOnlyStore:
    """Latest records of a state database, opened read-only so a live state is never written."""

    def __init__(self, state_dir: Path) -> None:
        path = (Path(state_dir) / "metadata.sqlite3").resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        self.root = Path(state_dir)
        self._db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)

    def records(self, collection: str) -> list[Any]:
        rows = self._db.execute("""
            SELECT payload FROM records WHERE revision IN (
                SELECT max(revision) FROM records WHERE collection = ? GROUP BY key
            ) ORDER BY key
        """, (collection,))
        return [json.loads(row[0]) for row in rows]

    def get_record(self, collection: str, key: str) -> Any:
        row = self._db.execute("""
            SELECT payload FROM records WHERE collection = ? AND key = ? ORDER BY revision DESC LIMIT 1
        """, (collection, key)).fetchone()
        return json.loads(row[0]) if row else None

    def object_path(self, key: str) -> Path:
        return self.root / "originals" / Path(*key.split("/"))

    def close(self) -> None:
        self._db.close()
