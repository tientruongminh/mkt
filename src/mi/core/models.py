"""Traceability chain (DRAFT, fields to be reviewed in M1).

Source -> Document -> FileVersion -> Page -> Chunk -> CandidateFigure -> VerifiedFact -> published cell -> Snapshot.
Field names of CandidateFigure follow the `schema` block of the UI prototype.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from mi.core.status import (
    Comparability,
    DocStatus,
    EmptyCellReason,
    EntityRole,
    EntityScope,
    FigureDecision,
    PeriodType,
    SourceType,
    ValidationOutcome,
    ValueType,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ---------- Reference data (M2) ----------

@dataclass
class Entity:
    id: str
    name: str
    role: EntityRole
    tier: int
    active: bool
    legal_name_vi: str | None = None
    parent: str | None = None
    aliases: list[str] = field(default_factory=list)


@dataclass
class Topic:
    """UI topic (id matches prototype topicNames)."""
    id: str
    label_en: str
    label_vi: str
    indicator_ids: list[str]
    rules: list[tuple[str, str]] = field(default_factory=list)


@dataclass
class Indicator:
    id: str
    topic_id: str
    label_en: str
    label_vi: str
    unit: str
    measure: str                    # ratio | stock | flow
    status: str = "draft"
    definition: str = "TBD"
    synonyms_vi: list[str] = field(default_factory=list)
    synonyms_en: list[str] = field(default_factory=list)
    time_basis: str | None = None
    comparability: str | None = None
    exclusions_and_review: str | None = None
    source_examples: str | None = None
    matching_terms: list[str] = field(default_factory=list)


@dataclass
class IndicatorCompetitorProfile:
    """Indicator-first dictionary level 2: how one entity discloses one topic."""
    topic_id: str
    entity_id: str
    disclosed: str
    comparability: Comparability | None
    comparability_label: str | None
    comparability_note: str | None
    usual_sources: Any = "TBD"
    expected_scope: EntityScope = EntityScope.UNKNOWN


@dataclass
class Source:
    domain: str
    publisher: str
    source_type: SourceType
    access: str
    reliability_tier: str = "TBD"


# ---------- Documents (M3-M6) ----------

@dataclass
class Document:
    id: str
    url: str | None
    status: DocStatus = DocStatus.SUBMITTED
    how_found: str = "unknown"        # baseline prompt / analyst / collector run / internal
    submitted_by: str = "unknown"
    claimed: dict[str, Any] = field(default_factory=dict)  # metadata claimed at intake
    title: str | None = None
    title_en: str | None = None
    publisher: str | None = None
    source_type: SourceType | None = None
    value_type: ValueType | None = None
    published: str | None = None
    period: str | None = None
    language: str | None = None
    entity_ids: list[str] = field(default_factory=list)
    scope: str | None = None
    access: str | None = None
    underlying_id: str | None = None   # when this document quotes another one
    is_internal: bool = False
    validation: ValidationOutcome | None = None
    reason_codes: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=utcnow)
    file_version_id: str | None = None


@dataclass
class FileVersion:
    document_id: str
    object_key: str
    sha256: str
    mime_type: str
    final_url: str | None
    fetched_at: datetime = field(default_factory=utcnow)


@dataclass
class Page:
    document_id: str
    page_no: int
    printed_label: str | None
    text: str
    ocr: bool = False
    file_version_id: str | None = None


@dataclass
class Chunk:
    id: str
    document_id: str
    page_no: int | None
    section_path: list[str]
    kind: str                         # paragraph | table | note
    text: str
    language: str | None = None
    inherited_entity_id: str | None = None
    relevant: bool | None = None
    relevance_reason: str | None = None
    file_version_id: str | None = None
    printed_label: str | None = None
    extraction_method: str = "unknown"
    warnings: list[str] = field(default_factory=list)
    row_label: str | None = None
    column_label: str | None = None
    period_label: str | None = None
    unit_label: str | None = None
    footnote: str | None = None
    web_anchor: str | None = None
    entity_scope: str | None = None
    # Optional position in source coordinates as [x0, y0, x1, y1].
    bbox: list[float] | None = None
    is_internal: bool = False


# ---------- Figures (M8-M10) ----------

@dataclass
class CandidateFigure:
    id: str
    chunk_id: str
    document_id: str
    company_id: str
    entity_scope: EntityScope
    metric: str                       # indicator id
    definition_id: str | None
    basis: str | None                 # whole_book | product:<name>
    period_type: PeriodType | None
    period_end: str | None
    value: float | None
    unit: str | None
    display_text: str                 # as shown, e.g. "≈4%", "<17%"
    qualifier: str | None             # nearly / below / over / range
    source_wording: str               # exact quote, original language
    value_type: ValueType
    page: int | None
    section: str | None
    underlying_document_id: str | None = None
    derived_from: list[str] = field(default_factory=list)
    confidence: float | None = None
    dictionary_version: str | None = None
    file_version_id: str | None = None
    source_url: str | None = None
    subject_id: str | None = None
    period_start: str | None = None
    comparison_basis: str | None = None
    period_evidence: str | None = None
    comparison_evidence: str | None = None
    raw_value: str | None = None
    raw_unit: str | None = None
    raw_qualifier: str | None = None
    range_end: float | None = None
    publisher: str | None = None
    # Offsets into Chunk.text. A repeated quote needs an explicit offset.
    quote_start: int | None = None
    quote_end: int | None = None


@dataclass
class VerifiedFact:
    candidate_id: str
    verified: bool
    checks: dict[str, str] = field(default_factory=dict)
    reviewer: str | None = None
    note: str | None = None
    checked_on: datetime = field(default_factory=utcnow)
    decision: FigureDecision = FigureDecision.UNDER_REVIEW
    reasons: list[str] = field(default_factory=list)
    dictionary_version: str | None = None
    id: str | None = None
    previous_decision_id: str | None = None


@dataclass
class Gap:
    entity_id: str
    topic_id: str | None
    period: str
    expected_document: str | None
    reason: EmptyCellReason


@dataclass
class Snapshot:
    id: str
    label: str
    created_by: str
    payload: dict[str, Any]
    created_at: datetime = field(default_factory=utcnow)


# ---------- Audit ----------

@dataclass(frozen=True)
class Decision:
    """One append-only log line: who/what decided, on which item, and why."""
    stage: str
    item_id: str
    action: str
    reason: str
    actor: str                        # code | ai:<prompt-version> | human:<name>
    detail: dict[str, Any] = field(default_factory=dict)
    at: datetime = field(default_factory=utcnow)
