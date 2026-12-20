"""Report periods: ids, windows and Vietnamese labels for day, week, month and year reports."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

KINDS = ("day", "week", "month", "year")
KIND_LABELS = {"day": "Ngày", "week": "Tuần", "month": "Tháng", "year": "Năm"}
# How far back the analysts look for trends, by report kind (days).
LOOKBACK = {"day": 30, "week": 120, "month": 400, "year": 1200}


@dataclass(frozen=True)
class Period:
    kind: str
    id: str
    start: date
    end: date

    @property
    def label(self) -> str:
        s, e = self.start, self.end
        if self.kind == "day":
            return f"Ngày {s:%d/%m/%Y}"
        if self.kind == "week":
            left = f"{s.day}" if s.month == e.month else f"{s.day}/{s.month}"
            return f"Tuần {left}–{e:%d/%m/%Y}".replace("Tuần 0", "Tuần ")
        if self.kind == "month":
            return f"Tháng {s.month}/{s.year}"
        return f"Năm {s.year}"

    @property
    def kind_label(self) -> str:
        return KIND_LABELS[self.kind]

    def contains(self, day: date | None) -> bool:
        return day is not None and self.start <= day <= self.end

    def lookback_start(self) -> date:
        return self.end - timedelta(days=LOOKBACK[self.kind])


def period_for(kind: str, today: date) -> Period:
    """The latest complete period on `today` (a week report published Monday covers the week before)."""
    if kind not in KINDS:
        raise ValueError(f"unknown report kind: {kind}")
    if kind == "day":
        return parse(today.isoformat())
    if kind == "week":
        last_sunday = today - timedelta(days=today.isoweekday() % 7)
        if today.isoweekday() == 7:
            last_sunday = today
        year, week, _ = last_sunday.isocalendar()
        return parse(f"{year}-W{week:02d}")
    if kind == "month":
        previous = today.replace(day=1) - timedelta(days=1)
        return parse(f"{previous.year}-{previous.month:02d}")
    return parse(str(today.year - 1))


def parse(period_id: str) -> Period:
    """'2026-12-20', '2026-W51', '2026-12' or '2026'."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", period_id):
        day = date.fromisoformat(period_id)
        return Period("day", period_id, day, day)
    match = re.fullmatch(r"(\d{4})-W(\d{2})", period_id)
    if match:
        start = date.fromisocalendar(int(match[1]), int(match[2]), 1)
        return Period("week", period_id, start, start + timedelta(days=6))
    match = re.fullmatch(r"(\d{4})-(\d{2})", period_id)
    if match:
        start = date(int(match[1]), int(match[2]), 1)
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return Period("month", period_id, start, end)
    if re.fullmatch(r"\d{4}", period_id):
        year = int(period_id)
        return Period("year", period_id, date(year, 1, 1), date(year, 12, 31))
    raise ValueError(f"unknown period id: {period_id}")
