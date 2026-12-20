"""Propose and approve qualitative insights with exact PDF evidence."""

import re
from urllib.parse import urlsplit, urlunsplit

from mi.core.models import utcnow
from mi.core.status import DocStatus, SourceType, ValueType
from mi.mapping.records import get_chunks, stable_id
from mi.reference.entities import find_mentions, folded

_READY = {DocStatus.ACCEPTED, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}
_OTHER = "other"
_CUES = re.compile(
    r"\bbecause\b|due to|driven by|reflects?|as a result|definition|methodology|changed|"
    r"strategy|plans? to|expects?|risk|restructur|nguyen nhan|do |nho |phan anh|"
    r"dinh nghia|phuong phap|thay doi|ke hoach|ky vong|rui ro|tai co cau|"
    r"partnership|launch(?:ed|es)?|hop tac|ra mat"
)


def _topic_labels(ctx):
    return {key: item.label_vi for key, item in ctx.reference.topics.items()} | {_OTHER: "Other"}


def _public_pdf(ctx, doc):
    if (doc.status not in _READY or doc.is_internal or doc.how_found == "internal"
            or doc.source_type == SourceType.INTERNAL or doc.value_type == ValueType.INTERNAL):
        return None
    version = ctx.store.get_record("file_versions", doc.file_version_id) if doc.file_version_id else None
    if version and version.get("mime_type") == "application/pdf" and not version.get("is_internal"):
        return version
    return None


def generate(ctx, source):
    docs = [doc for doc in ctx.store.all_documents() if source in {doc.id, doc.claimed.get("id")}]
    if len(docs) != 1 or not _public_pdf(ctx, docs[0]):
        raise ValueError("choose one accepted public PDF by document ID or manifest source ID")
    doc = docs[0]
    version = doc.file_version_id
    dictionary = ctx.reference.dictionary_version
    identity = stable_id("insights-v1", doc.id, version, dictionary)
    run_key = stable_id("insights-v2", doc.id, version, dictionary)
    existing = ctx.store.get_record("insight_runs", run_key)
    if existing is not None:
        return [ctx.store.get_record("insight_decisions", item) for item in existing]

    companies = {ctx.reference.benchmark().id, *(e.id for e in ctx.reference.competitors())}
    chunks = get_chunks(ctx, doc)
    if any(chunk.is_internal for chunk in chunks):
        raise ValueError("internal or mixed evidence must stay local")
    passages = {}
    for chunk in chunks:
        if (chunk.kind != "paragraph" or not chunk.page_no or not chunk.text.strip()
                or any(warning != "ocr_confirmed" for warning in chunk.warnings)
                or (chunk.extraction_method == "ocr" and "ocr_confirmed" not in chunk.warnings)):
            continue
        match = find_mentions(chunk.text, ctx.reference.entities)
        subject = chunk.inherited_entity_id or (match[0] if len(match) == 1 else None)
        if subject in companies and _CUES.search(folded(chunk.text)):
            passages[chunk.id] = {"chunk_id": chunk.id, "company_id": subject,
                                  "page": chunk.page_no, "text": chunk.text[:1600]}
        if len(passages) == 12:
            break

    proposals = []
    if passages:
        topics = _topic_labels(ctx)
        result = ctx.llm.complete("insights.public.v2", {
            "instructions": (
                "Select at most three materially useful qualitative insights for risk or management. "
                "Use only the supplied evidence. Prioritize disclosed drivers, definition changes, risks, "
                "or announced plans. Skip pure numerical restatements and promotional wording. "
                "Use topic_id other for a material company development outside the listed topics. "
                "Write one Vietnamese sentence per insight. Label a plan as a plan and a forecast as a forecast. "
                'Return {"insights": [{"chunk_id": "...", "topic_id": "...", '
                '"summary": "...", "quote": "..."}]}. The quote must be a continuous verbatim excerpt '
                "supporting the full summary. Return an empty list if none qualify."
            ),
            "topics": topics,
            "evidence": list(passages.values()),
        }, contains_internal_data=False)
        raw = result.get("insights")
        if not isinstance(raw, list):
            raise ValueError("model response must include an insights list")
        for item in raw:
            if not isinstance(item, dict) or any(not isinstance(item.get(key), str)
                                                 for key in ("chunk_id", "topic_id", "summary", "quote")):
                continue
            evidence = passages.get(item["chunk_id"])
            quote, summary = item["quote"].strip(), item["summary"].strip()
            if (not evidence or item["topic_id"] not in topics or not 0 < len(summary) <= 450
                    or len(quote) < 20 or quote not in evidence["text"]):
                continue
            insight_id = stable_id(identity, item["chunk_id"], quote, item["topic_id"])
            if any(record["id"] == insight_id for record in proposals):
                continue
            proposals.append({"chunk_id": item["chunk_id"], "topic_id": item["topic_id"],
                              "quote": quote, "summary": summary, "id": insight_id,
                              "document_id": doc.id, "file_version_id": version, "dictionary_version": dictionary,
                              "company_id": evidence["company_id"], "page": evidence["page"],
                              "status": "under_review"})
            if len(proposals) == 3:
                break
        if raw and not proposals:
            raise ValueError("no model proposal contained valid source evidence")
    with ctx.store.transaction():
        if ctx.store.get_document(doc.id).file_version_id != version:
            raise ValueError("document version changed while generating insights")
        existing = ctx.store.get_record("insight_runs", run_key)
        if existing is not None:
            return [ctx.store.get_record("insight_decisions", item) for item in existing]
        for index, row in enumerate(proposals):
            reviewed = ctx.store.get_record("insight_decisions", row["id"])
            if reviewed is None:
                ctx.store.put_record("insight_decisions", row["id"], row)
            else:
                proposals[index] = reviewed
        ctx.store.put_record("insight_runs", run_key, [row["id"] for row in proposals])
    return proposals


def review(ctx, insight_id, status, by, reason, summary=None):
    if status not in {"approved", "excluded", "under_review"}:
        raise ValueError("invalid insight review status")
    if not by.strip() or not reason.strip():
        raise ValueError("reviewer and reason are required")
    if summary is not None and not 0 < len(summary.strip()) <= 450:
        raise ValueError("edited summary must contain 1 to 450 characters")
    with ctx.store.transaction():
        row = ctx.store.get_record("insight_decisions", insight_id)
        if row is None:
            raise ValueError("unknown insight ID")
        timestamp = utcnow().isoformat()
        updated = row | {"status": status, "reviewer": by.strip(), "reason": reason.strip(),
                         "reviewed_at": timestamp, "review_id": stable_id(insight_id, timestamp),
                         "summary": row["summary"] if summary is None else summary.strip()}
        ctx.store.put_record("insight_decisions", insight_id, updated)
    return updated


def published(ctx):
    """Project approved current insights and their versioned evidence into the ID-pinned batch."""
    documents = {doc.id: doc for doc in ctx.store.all_documents()}
    companies = {ctx.reference.benchmark().id, *(e.id for e in ctx.reference.competitors())}
    topics = _topic_labels(ctx)
    chunks_by_doc = {}
    rows = []
    for item in ctx.store.records("insight_decisions"):
        if (item["status"] != "approved" or item["company_id"] not in companies
                or item["topic_id"] not in topics):
            continue
        doc = documents.get(item["document_id"])
        if (not doc or doc.file_version_id != item["file_version_id"]
                or item["dictionary_version"] != ctx.reference.dictionary_version):
            continue
        version = _public_pdf(ctx, doc)
        if not version:
            continue
        if doc.id not in chunks_by_doc:
            chunks_by_doc[doc.id] = {chunk.id: chunk for chunk in get_chunks(ctx, doc)}
        chunk = chunks_by_doc[doc.id].get(item["chunk_id"])
        if not chunk or chunk.is_internal or chunk.page_no != item["page"] or item["quote"] not in chunk.text:
            raise ValueError(f"insight evidence does not match the approved source: {item['id']}")
        url = urlsplit(version.get("final_url") or doc.url)
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("insight evidence requires a public PDF URL")
        rows.append(item | {
            "report_period": doc.period, "title": doc.title or doc.claimed.get("title") or doc.id,
            "topic_label": topics[item["topic_id"]],
            "publisher": doc.publisher, "original_url": urlunsplit(url._replace(fragment="")),
            "object_key": version["object_key"], "sha256": version["sha256"],
        })
    return sorted(rows, key=lambda row: row["id"])
