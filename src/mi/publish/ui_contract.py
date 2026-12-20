"""M10 - Data contract between this pipeline and the UI project.

The two are separate deployments. The pipeline writes tables to Hadoop (Hive / Impala); the UI project reads
them. Nothing else connects the two, so this module is the contract.

The prototype UI (market intelligence 2026-11-30.html, owned by the UI project) reads one object `DATA`.
Each top-level key of `DATA` must be rebuildable from these tables, so the UI's layout, views and wording do
not change. The UI project builds `DATA` (or an equivalent) from the tables; the pipeline does not.

Tables are append-only (no UPDATE / DELETE): a change is a new row with a timestamp and a reason; the current
state is the latest row. Column lists below are DRAFT: `obs` and `docs` columns are the prototype's fields.

Not produced by the pipeline (analyst-written, stored by the UI side or by analysts): `developments`, `agenda`,
`exhibitNotes`, headline texts, the benchmark card. The pipeline never overwrites them.

RESEARCH TODO
- Final table and column design, partitioning, naming (settings: storage.hive.table_prefix).
- How the UI reaches the tables (a browser cannot read Hive / Impala directly: needs an access layer on the UI side).
- Where analyst decisions are stored (hold queue, figure review, dictionary proposals, frozen Briefs) and which
  side writes them.
- Formatting rules (display text, dates, period sort key) and the second <script> lists of the prototype
  (companyIds, topicNames, additionalFields, exhibitNotes, meetingTopics): which table feeds each.
- Whether `handoff`, `arch`, `schema` stay static text in the UI.
"""

from __future__ import annotations

from dataclasses import asdict
from urllib.parse import urlsplit, urlunsplit

from mi import insights
from mi.coverage import expectations, gaps

OBS_FIELDS = ["id", "company", "metric", "period", "sort", "display", "num", "valueType", "doc",
              "scope", "scopeShort", "definition", "loc", "quote"]

DOC_FIELDS = ["id", "title", "titleEn", "short", "publisher", "published", "period", "type", "valueType",
              "underlying", "companies", "scope", "access", "lang", "url", "pdf", "pages", "note", "limit"]

PROTOTYPE_METRICS = {"npl_ratio": "npl", "loan_growth": "growth"}

# table (without prefix) -> what it holds and which `DATA` key it feeds
TABLES: dict[str, str] = {
    "obs": "published figures with source quote and location -> DATA.obs",
    "docs": "evidence library: document metadata, original file path on HDFS -> DATA.docs",
    "companies": "benchmark, competitors, sector, parents -> DATA.companies",
    "comparable": "comparability of each competitor per topic vs HCVN -> DATA.comparable",
    "metrics": "topics and indicators with interpretation rules -> DATA.metrics",
    "empty_cells": "why a cell is empty (not searched / not accessible / under review / no disclosure / not yet due)",
    "snapshots": "frozen Briefs (analyst action) -> DATA.meta, DATA.agenda",
    "decision_log": "who or what decided what, when and why (append-only audit trail)",
    "runs": "one row per pipeline run: start, end, result, counts",
    "lineage": "evidence version, original hash and location for every obs row",
    "publication_review": "approved facts withheld because the disclosed values or definitions conflict",
    "insights": "approved qualitative findings with versioned PDF evidence",
}


def build_tables(ctx, cells: list[dict], decisions: list[dict]) -> dict[str, list[dict]]:
    """Build one edition using the prototype's obs and docs fields."""
    tables = {name: [] for name in TABLES}
    tables["insights"] = insights.published(ctx)
    documents = {}
    for cell in cells:
        fact, doc, version = cell["_fact"], cell["_document"], cell["_version"]
        tables["obs"].append({field: cell[field] for field in OBS_FIELDS} |
                             {"metric": PROTOTYPE_METRICS.get(cell["metric"], cell["metric"])})
        source = urlsplit(version.get("final_url") or doc.url)
        if source.scheme not in {"https", "http"} or not source.hostname:
            raise ValueError(f"{fact['id']}: invalid public source URL")
        url = urlunsplit(source._replace(fragment=""))
        doc_row = documents.setdefault(cell["doc"], {
            "id": cell["doc"], "title": doc.title or doc.claimed.get("title") or doc.id,
            "titleEn": doc.title_en, "short": doc.claimed.get("short") or doc.title or doc.id,
            "publisher": doc.publisher or doc.claimed.get("publisher"), "published": doc.published,
            "period": doc.period, "type": doc.claimed.get("type") or doc.source_type,
            "valueType": doc.value_type or fact["value_type"], "underlying": doc.underlying_id,
            "companies": sorted(set(doc.entity_ids)), "scope": doc.scope, "access": doc.access or "Free",
            "lang": doc.language, "url": url, "pdf": version["mime_type"] == "application/pdf",
            "pages": [], "note": doc.claimed.get("note"), "limit": doc.claimed.get("limit"),
        })
        if cell["company"] not in doc_row["companies"]:
            doc_row["companies"].append(cell["company"])
        if doc_row["pdf"]:
            loc = {"page": fact["page"], "label": cell["loc"]}
            fragment = f"page={fact['page']}"
        else:
            loc = {"label": cell["loc"]}
            fragment = fact["anchor"].lstrip("#")
        if loc not in doc_row["pages"]:
            doc_row["pages"].append(loc)
        tables["lineage"].append({key: fact.get(key) for key in (
            "chunk_id", "file_version_id", "document_id", "dictionary_version", "page", "anchor",
            "metric", "unit", "raw_unit", "raw_value", "raw_qualifier", "qualifier", "range", "basis",
            "period_start", "period_end", "period_type", "definition_id", "comparison_basis", "decision_id",
        )} | {"obs_id": cell["id"], "sha256": version["sha256"], "object_key": version["object_key"],
              "source_url": urlunsplit(source._replace(fragment=fragment))})
    for row in documents.values():
        row["companies"].sort()
        row["pages"].sort(key=lambda page: (page.get("page", 0), page["label"]))
    tables["docs"] = [documents[key] for key in sorted(documents)]
    entities = [ctx.reference.benchmark(), *ctx.reference.competitors()]
    tables["companies"] = [{"id": entity.id, "name": entity.name,
                            "parent": ctx.reference.entities[entity.parent].name if entity.parent else None}
                           for entity in entities]
    tables["comparable"] = [
        {"topic": p.topic_id, "company": p.entity_id, "color": p.comparability,
         "label": p.comparability_label, "note": p.comparability_note}
        for p in ctx.reference.profiles if p.comparability and p.entity_id in {e.id for e in entities}
    ]
    tables["metrics"] = [
        {"id": topic.id, "label": topic.label_en, "labelVi": topic.label_vi, "rules": topic.rules,
         "indicators": [asdict(ctx.reference.indicators[key]) for key in topic.indicator_ids]}
        for topic in ctx.reference.topics.values()
    ]
    tables["empty_cells"] = gaps.empty_cells(ctx, cells, decisions, expectations.expected_documents(ctx))
    tables["publication_review"] = [row for row in decisions if "fact_ids" in row]
    tables["snapshots"] = ctx.store.records("snapshots")
    tables["runs"] = [
        {key: row.get(key) for key in ("id", "job", "started_at", "finished_at", "result")}
        for row in ctx.store.records("runs") if row.get("finished_at")
    ]
    published_documents = {cell["_document"].id for cell in cells}
    tables["decision_log"] = [
        {"stage": entry.stage, "item_id": entry.item_id, "action": entry.action, "at": entry.at}
        for entry in ctx.log.entries() if entry.item_id in published_documents
    ]
    return tables


def validate(tables: dict[str, list[dict]]) -> None:
    if set(tables) | {"insights"} != set(TABLES):
        raise ValueError("publication table set differs from the UI contract")
    docs = {row["id"]: row for row in tables["docs"]}
    lineage = {row["obs_id"]: row for row in tables["lineage"]}
    if len(docs) != len(tables["docs"]) or len(lineage) != len(tables["lineage"]):
        raise ValueError("duplicate document or lineage ID")
    if any(not set(DOC_FIELDS) <= row.keys() for row in docs.values()):
        raise ValueError("incomplete docs row")
    cells = set()
    obs_ids = set()
    for row in tables["obs"]:
        if not set(OBS_FIELDS) <= row.keys() or not isinstance(row["sort"], str):
            raise ValueError("invalid obs row")
        key = (row["company"], row["metric"], row["period"])
        if key in cells or row["id"] in obs_ids:
            raise ValueError(f"duplicate main observation: {key}")
        cells.add(key)
        obs_ids.add(row["id"])
        if row["doc"] not in docs or lineage.get(row["id"], {}).get("file_version_id") != row["doc"]:
            raise ValueError(f"observation {row['id']} does not link to its evidence version")
    if obs_ids != lineage.keys():
        raise ValueError("publication has orphaned lineage rows")
