"""Shared status lists (DRAFT, to be reviewed in M1).

Values marked "from prototype" mirror the UI prototype so the UI can be fed without changes.
"""

from enum import Enum, IntEnum


class DocStatus(str, Enum):
    """Lifecycle of a document through the main pipeline. Nothing is deleted; statuses only move forward."""
    SUBMITTED = "submitted"          # intake received a link/file
    QUEUED = "queued"                # registered, waiting for retrieval
    FETCHED = "fetched"              # original stored unchanged
    NOT_ACCESSIBLE = "not_accessible"  # login/paywall/error: kept with reason
    EXTRACTED = "extracted"          # pages + chunks available
    ACCEPTED = "accepted"            # validation passed
    HELD = "held"                    # waiting for a human decision
    REJECTED = "rejected"            # kept, with reason codes
    MAPPED = "mapped"                # chunks matched to dictionary, candidate figures extracted
    VERIFIED = "verified"            # figures checked / reviewed
    PUBLISHED = "published"          # figures available to the UI layer


class FigureDecision(str, Enum):
    APPROVED = "approved"
    UNDER_REVIEW = "under_review"
    EXCLUDED = "excluded"


class ValidationOutcome(str, Enum):
    ACCEPT = "accept"
    HOLD = "hold"
    REJECT = "reject"


class ValueType(str, Enum):
    """From prototype (docs/obs valueType), plus INTERNAL for Home Credit internal data."""
    AUDITED = "audited"
    COMPANY = "company"
    PARENT = "parent"
    RATING = "rating"
    ANALYST = "analyst"
    PRESS = "press"
    DERIVED = "derived"        # present in prototype; not produced while display.show_derived_values is false
    TARGET = "target"          # from prototype schema
    UNVERIFIED = "unverified"
    PREVIEW = "preview"        # paid report demo
    INTERNAL = "internal"


class EvidenceStrength(IntEnum):
    """From prototype: strength bars 1-4. Meaning of each level: TBD."""
    ONE = 1
    TWO = 2
    THREE = 3
    FOUR = 4


class EntityScope(str, Enum):
    """From prototype schema: entity_scope."""
    STANDALONE = "standalone"
    CONSOLIDATED = "consolidated"
    BANK_ONLY = "bank_only"
    SECTOR = "sector"
    UNKNOWN = "unknown"


class EntityRole(str, Enum):
    BENCHMARK = "benchmark"
    COMPETITOR = "competitor"
    SECTOR = "sector"
    PARENT = "parent"


class PeriodType(str, Enum):
    """From prototype schema: period_type."""
    FY = "FY"
    H1 = "1H"
    Q = "Q"
    YTD = "YTD"
    CAGR = "CAGR"


class SourceType(str, Enum):
    AUDITED_FS = "audited_fs"
    ANNUAL_REPORT = "annual_report"
    INTERIM_FS = "interim_fs"
    RATING_REPORT = "rating_report"
    BROKER_RESEARCH = "broker_research"
    INDUSTRY_REPORT = "industry_report"
    NEWS = "news"
    MIRROR = "mirror"
    WEBSITE = "website"
    REGULATOR = "regulator"
    INTERNAL = "internal"


class EmptyCellReason(str, Enum):
    """Why a UI cell is empty. Never shown as zero or a guess."""
    NOT_SEARCHED = "not_searched"
    NOT_ACCESSIBLE = "not_accessible"
    UNDER_REVIEW = "under_review"
    NO_DISCLOSURE_FOUND = "no_disclosure_found"
    NOT_YET_DUE = "not_yet_due"


class Comparability(str, Enum):
    """From prototype `comparable`: colour of the comparability chip vs HCVN."""
    GREEN = "green"
    AMBER = "amber"
    RED = "red"
