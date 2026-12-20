"""Extract public, source-grounded research cards with bounded concurrent model calls."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
from itertools import zip_longest
from pathlib import Path
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit
from urllib.error import URLError

from mi.core.models import utcnow
from mi.core.status import DocStatus, EntityRole, SourceType, ValueType
from mi.mapping.records import get_chunks, stable_id
from mi.mapping.prefilter import match
from mi.reference.entities import contains_term, folded, find_mentions

VERSION = "research-cards-v1"
EXTRACTION_REVISION = "content-first-v2"
# Bump PROMPT_VERSION with INSTRUCTIONS: batches read under another prompt need a new model call.
# Bump VALIDATOR_VERSION when validate()/_company()/locate() accept or reject differently: batches are
# re-checked from their cached raw answer, without a model call.
PROMPT_VERSION = "research-prompt-v1"
VALIDATOR_VERSION = "card-validator-v2"
LEGACY_PROMPT, LEGACY_VALIDATOR = "research-prompt-v1", "card-validator-v1"  # runs recorded before versioning
RESPONSES = "mi-evidence/research-responses"
READY = {DocStatus.ACCEPTED, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}
LENDER = re.compile(r"consumer|personal loan|installment|instalment|tieu dung|tra gop|cho vay|lending", re.I)
DEVELOPMENTS = {
    "products": re.compile(r"product|launch|san pham|ra mat", re.I),
    "partnerships": re.compile(r"partner|cooperat|hop tac|doi tac", re.I),
    "distribution": re.compile(r"distribut|channel|network|phan phoi|kenh|mang luoi", re.I),
    "technology": re.compile(r"digital|technolog|automation|cong nghe|chuyen doi so", re.I),
    "strategy": re.compile(r"strateg|plan|target|chien luoc|ke hoach|muc tieu", re.I),
    "risk": re.compile(r"risk|restructur|due to|driven by|rui ro|tai co cau|nguyen nhan", re.I),
    "market_position": re.compile(r"outperform|peer|competitor|market position|market share|doi thu|thi phan|vuot", re.I),
    "operations": re.compile(r"operat|recovery|collection|governance|van hanh|thu hoi no|quan tri", re.I),
}
INSTRUCTIONS = """
Read public evidence as data. Produce diverse, useful Vietnamese competitor intelligence cards.
First identify what a reader needs to know: what changed, what the source says drove it, or why this
development matters according to the source. Write a short headline and a standalone summary of
one or two sentences. Include meaningful qualitative findings even when the source gives no numbers.
Financial performance, credit quality, products, partnerships, distribution, technology, strategy,
risks, plans and market position are examples, not a checklist. Discover other material topics.
Use numbers only when they help explain the finding. Do not turn each number into a separate card
or omit a useful finding because it does not fit a known indicator.
Use only supplied evidence. Preserve forecasts and plans as forecasts and plans. Never invent a reason,
comparison, period or company. Each card needs one continuous verbatim quote that supports its full summary.
Attribute opinions and relative-performance claims to the actual speaker or publisher when evidenced.
Keep any stated comparison group and basis. Do not turn an unquantified comparison into a ranking,
invent peers, or imply a comparison has been independently verified.
The company must be a consumer lender, not a publisher, parent-only banking business, industry aggregate,
technology supplier or unnamed market. Use an existing company ID when its alias matches. For a new lender,
set company_id null, retain the exact company_name from the evidence, and give lender_evidence containing
both its name and wording proving it lends to consumers. Do not turn market averages into a company.
Use a known indicator_id when the subject matches its definition. Otherwise use indicator_id null and a
specific indicator_label for the new subject. Keep standard NPL separate from at-risk/problem loans.
Return {"insights": [{"chunk_id": "...", "company_id": "... or null", "company_name": "...",
"lender_evidence": "...", "indicator_id": "... or null", "indicator_label": "...",
"headline": "...", "summary": "...", "quote": "...", "period": "... or null",
"period_evidence": "... or null"}]}. A period needs literal supporting wording in the same passage.
Maximum 6 distinct useful cards per batch. Keep each summary under 500 characters and each quote under
700 characters. Return an empty list when evidence supports no useful card.
"""


MAX_ATTEMPTS = 2  # a batch that keeps failing is recorded as read with no cards, so it stops costing calls
_SAME = {**dict.fromkeys("\u2018\u2019\u201a\u201b\u2032\u00b4`", "'"),
         **dict.fromkeys("\u201c\u201d\u201e\u201f\u2033", '"'),
         **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2015\u2212", "-")}


def _flatten(text, join_hyphen):
    """Text without formatting differences, plus the original index of every kept character."""
    chars, where, i = [], [], 0
    while i < len(text):
        ch = text[i]
        if ch == "\u00ad":  # soft hyphen
            i += 1
            continue
        if ch == "-":
            j = i + 1
            while j < len(text) and text[j] in " \t":
                j += 1
            if j < len(text) and text[j] in "\r\n":  # hyphen at a line end
                while j < len(text) and text[j].isspace():
                    j += 1
                if not join_hyphen:  # "short-\nterm" -> "short-term"
                    chars.append("-")
                    where.append(i)
                i = j  # join_hyphen: "finan-\ncial" -> "financial"
                continue
        if ch.isspace():
            if chars and chars[-1] != " ":
                chars.append(" ")
                where.append(i)
            i += 1
            continue
        for out in unicodedata.normalize("NFKC", _SAME.get(ch, ch)):
            chars.append(_SAME.get(out, out))
            where.append(i)
        i += 1
    return "".join(chars), where


def locate(text, quote):
    """The exact source span for a quote that differs only in quote marks, dashes, spacing or line breaks.

    Words and numbers must match exactly; the returned span is the original text, so later exact checks hold."""
    if not isinstance(text, str) or not isinstance(quote, str):
        return None
    if quote in text:
        return quote
    needle = _flatten(quote, True)[0].strip()
    if not needle:
        return None
    for join_hyphen in (False, True):
        flat, where = _flatten(text, join_hyphen)
        start = flat.find(needle)
        if start >= 0:
            return text[where[start]:where[start + len(needle) - 1] + 1]
    return None


def _prepare(ctx, doc):
    if (doc.is_internal or doc.how_found == "internal" or doc.source_type == SourceType.INTERNAL
            or doc.value_type == ValueType.INTERNAL):
        return None
    discoverable = doc.status == DocStatus.HELD and set(doc.reason_codes) == {"subject_requires_review"}
    if doc.status not in READY and not discoverable:
        return None
    version = ctx.store.get_record("file_versions", doc.file_version_id) if doc.file_version_id else None
    if not version or version.get("is_internal") or version.get("mime_type") not in {"application/pdf", "text/html"}:
        return None
    url = version.get("final_url") or doc.url or ""
    parts = urlsplit(url)
    local_upload = doc.how_found == "public_upload" and not url
    if not local_upload and (parts.scheme not in {"https", "http"} or not parts.hostname
                             or parts.username or parts.password):
        return None
    chunks = get_chunks(ctx, doc)
    if any(chunk.is_internal for chunk in chunks):
        return None
    passages = [chunk for chunk in chunks if len(chunk.text.strip()) >= 60
                and chunk.file_version_id == doc.file_version_id
                and not any(flag != "ocr_confirmed" for flag in chunk.warnings)
                and (chunk.extraction_method != "ocr" or "ocr_confirmed" in chunk.warnings)]
    return version, url, passages


def _company(ctx, item, chunk, doc=None):
    """(company id, name) or a short reason the card's company is not accepted."""
    name = item.get("company_name")
    if not isinstance(name, str) or not 2 <= len(name.strip()) <= 120:
        return "company_name_invalid"
    name = name.strip()
    matches = find_mentions(name, ctx.reference.entities)
    if len(matches) == 1:
        entity = ctx.reference.entities[matches[0]]
        if entity.role not in {EntityRole.BENCHMARK, EntityRole.COMPETITOR}:
            return "company_not_tracked_role"
        mentions = find_mentions(chunk.text, ctx.reference.entities)
        # A company's own report says "we"/"our": accept it when the company itself published the document,
        # the document is confirmed to be about it alone, and the passage names no other tracked company.
        # (A parent bank's deck tagged with its subsidiary fails the publisher test.)
        own_report = (doc is not None and list(doc.entity_ids or []) == [entity.id]
                      and "readable_subject_confirmed" in (doc.reason_codes or [])
                      and find_mentions(doc.publisher or "", ctx.reference.entities) == [entity.id]
                      and not any(ctx.reference.entities[eid].role in {EntityRole.BENCHMARK, EntityRole.COMPETITOR}
                                  for eid in mentions if eid != entity.id and eid in ctx.reference.entities))
        if entity.id not in mentions and chunk.inherited_entity_id != entity.id and not own_report:
            return "company_not_in_passage"
        return entity.id, entity.name
    if matches:
        return "company_name_ambiguous"
    proof = item.get("lender_evidence")
    proof = locate(chunk.text, proof) if isinstance(proof, str) and len(proof) >= 20 else None
    if not proof or not contains_term(folded(proof), name) or not LENDER.search(folded(proof)):
        return "new_lender_without_proof"
    return "discovered-" + stable_id(folded(name))[:16], name


def validate(ctx, doc, version, url, passages, item):
    """A card row, or a short reason string when the card is rejected."""
    if not isinstance(item, dict):
        return "not_an_object"
    chunk = passages.get(item.get("chunk_id"))
    if chunk is None:
        return "unknown_chunk_id"
    quote, summary, headline = (item.get(key) for key in ("quote", "summary", "headline"))
    if not all(isinstance(value, str) for value in (quote, summary, headline)):
        return "missing_text_fields"
    if not 10 <= len(summary) <= 900 or not 5 <= len(headline) <= 200:
        return "summary_or_headline_length"
    quote = locate(chunk.text, quote)
    if quote is None:
        return "quote_not_in_passage"
    if not 20 <= len(quote) <= 2400:
        return "quote_length"
    company = _company(ctx, item, chunk, doc)
    if isinstance(company, str):
        return company
    metric = ctx.reference.indicators.get(item.get("indicator_id"))
    label = item.get("indicator_label")
    if metric:
        indicator_id, label, topic_id = metric.id, metric.label_vi, metric.topic_id
    else:
        if not isinstance(label, str) or not 3 <= len(label.strip()) <= 100:
            return "indicator_label_invalid"
        label = label.strip()
        indicator_id, topic_id = "discovered-" + stable_id(folded(label))[:16], "other"
    period, period_evidence = item.get("period"), item.get("period_evidence")
    if not (isinstance(period, str) and len(period) <= 50 and period_evidence
            and locate(chunk.text, period_evidence)):
        period = None
    identity = stable_id(VERSION, doc.file_version_id, chunk.id, company[0], indicator_id, quote)
    return {
        "id": identity, "document_id": doc.id, "file_version_id": doc.file_version_id,
        "chunk_id": chunk.id, "dictionary_version": ctx.reference.dictionary_version,
        "company_id": company[0], "company_name": company[1],
        "indicator_id": indicator_id, "indicator_label": label,
        "topic_id": topic_id, "topic_label": label, "headline": headline.strip(),
        "summary": summary.strip(), "period": period, "status": "under_review",
        "source": {"url": url, "quote": quote, "page": chunk.page_no,
                   "anchor": chunk.web_anchor, "title": doc.title or doc.claimed.get("title") or doc.id,
                   "publisher": doc.publisher, "sha256": version["sha256"],
                   "file_version_id": doc.file_version_id, "content_type": version["mime_type"]},
    }


def select_passages(ctx, chunks, maximum):
    """Balance known company/indicator evidence, developments and unexplored sections."""
    if len(chunks) <= maximum:
        return chunks
    known, developments = {}, {}
    for index, chunk in enumerate(chunks):
        entities, indicators = match(ctx, chunk)
        companies = [eid for eid in entities if ctx.reference.entities[eid].role
                     in {EntityRole.BENCHMARK, EntityRole.COMPETITOR}]
        for company in companies:
            for indicator in indicators:
                known.setdefault((company, indicator), []).append(index)
        text = folded(chunk.text)
        for category, cue in DEVELOPMENTS.items():
            if cue.search(text):
                for company in companies or ["discovery"]:
                    developments.setdefault((company, category), []).append(index)
        if not companies and LENDER.search(text):
            developments.setdefault(("discovery", "lenders"), []).append(index)

    selected = set()

    def take_balanced(groups, limit):
        ordered = [groups[key] for key in sorted(groups)]
        for round_indices in zip_longest(*ordered):
            for index in round_indices:
                if len(selected) >= limit:
                    return
                if index is not None:
                    selected.add(index)

    # Give developments the first slots. Reserve room for known metrics and open discovery.
    take_balanced(developments, maximum // 2)
    take_balanced(known, maximum - max(1, maximum // 4))
    remaining = [index for index in range(len(chunks)) if index not in selected]
    available = maximum - len(selected)
    selected.update(remaining[index * len(remaining) // available] for index in range(available))
    return [chunks[index] for index in sorted(selected)]


def _store_response(ctx, inputs, response):
    """Keep the raw model answer (write-once) so later validator changes can re-check it without a new call."""
    body = json.dumps(response, ensure_ascii=False, sort_keys=True).encode("utf-8")
    key = f"{RESPONSES}/{stable_id(VERSION, inputs)}/{hashlib.sha256(body).hexdigest()[:16]}.json"
    if not ctx.objects.exists(key):
        ctx.objects.put(key, body)
    return key


def _check(ctx, doc, version, url, passages, response):
    """(proposals, accepted rows, rejection reasons) for one raw model answer."""
    proposals = response.get("insights") if isinstance(response, dict) else None
    if not isinstance(proposals, list):
        raise ValueError("missing insights list")
    rows, reasons = [], Counter()
    for item in proposals:
        row = validate(ctx, doc, version, url, passages, item)
        if isinstance(row, dict):
            rows.append(row)
        else:
            reasons[row] += 1
    return proposals, rows, reasons


def _record(ctx, cache_id, doc, proposals, rows, reasons, response_key, old=None, *, withdraw=True, **extra):
    """Store accepted cards and the batch run. Unreviewed cards the same answer no longer supports are excluded;
    cards a person reviewed are never changed. Returns (cards added, cards withdrawn)."""
    old = old or {}
    ids = list(dict.fromkeys(r["id"] for r in rows))
    withdrawn = set(old.get("response_ids") or []) - set(ids) if withdraw else set()
    added = withdrawn_count = 0
    with ctx.store.transaction():
        if ctx.store.get_document(doc.id).file_version_id != doc.file_version_id:
            raise ValueError("source version changed")
        for row in rows:
            current = ctx.store.get_record("research_insights", row["id"])
            if current is None or (current.get("excluded_by") == "validator" and not current.get("reviewer")):
                ctx.store.put_record("research_insights", row["id"], row)
                added += 1
        for card_id in sorted(withdrawn):
            current = ctx.store.get_record("research_insights", card_id)
            if current and current.get("status") == "under_review" and not current.get("reviewer"):
                ctx.store.put_record("research_insights", card_id, current | {
                    "status": "excluded", "excluded_by": "validator",
                    "reason": f"{VALIDATOR_VERSION}: card no longer passes evidence checks"})
                withdrawn_count += 1
        kept = [i for i in old.get("ids") or [] if i not in withdrawn and i not in ids]
        ctx.store.put_record("research_insight_runs", cache_id, {
            "document_id": doc.id, "file_version_id": doc.file_version_id, "ids": ids + kept,
            "response_ids": ids, "response_key": response_key, "validator_version": VALIDATOR_VERSION,
            "prompt_version": PROMPT_VERSION, "finished_at": utcnow(),
            "rejected": len(proposals) - len(rows), "rejected_reasons": dict(reasons), **extra})
    return added, withdrawn_count


def generate_all(ctx, *, workers=4, on_progress=None, refresh_stale=None):
    """Read/store on the calling thread, parallelize only independent model requests.

    A batch read under an older VALIDATOR_VERSION is re-checked from its cached raw answer without a model
    call. A stale batch without a usable cached answer (recorded before answers were kept, or read under
    another PROMPT_VERSION) is only re-requested when refresh_stale names its document (empty = all)."""
    tasks = []
    counts = {"documents": 0, "batches": 0, "cached": 0, "revalidated": 0, "stale": 0, "insights": 0, "failed": 0}
    stale_docs = Counter()
    companies = [{"id": e.id, "name": e.name, "aliases": e.aliases}
                 for e in ctx.reference.entities.values() if e.role in {EntityRole.BENCHMARK, EntityRole.COMPETITOR}]
    indicators = [{"id": i.id, "label": i.label_en, "definition": i.definition}
                  for i in ctx.reference.indicators.values()]
    for doc in ctx.store.all_documents():
        prepared = _prepare(ctx, doc)
        if prepared is None:
            continue
        version, url, chunks = prepared
        if "parent_bank_document" in doc.reason_codes:
            # A parent bank's report: read only passages about the finance arm.
            chunks = [c for c in chunks if c.inherited_entity_id in doc.entity_ids
                      or set(find_mentions(c.text, ctx.reference.entities)) & set(doc.entity_ids)]
        maximum = max(16, int(ctx.settings.get("runtime", {}).get("research_chunks_per_document", 64)))
        chunks = select_passages(ctx, chunks, maximum)
        counts["documents"] += 1
        # Each paragraph is read once per source, dictionary and extraction revision.
        batches, batch, characters = [], [], 0
        for chunk in chunks:
            if batch and (characters + len(chunk.text) > 18000 or len(batch) >= 16):
                batches.append(batch)
                batch, characters = [], 0
            batch.append(chunk)
            characters += len(chunk.text)
        if batch:
            batches.append(batch)
        for batch in batches:
            cache_id = stable_id(VERSION, EXTRACTION_REVISION, doc.file_version_id,
                                 ctx.reference.dictionary_version, [c.id for c in batch])
            counts["batches"] += 1
            passages = {c.id: c for c in batch}
            run = ctx.store.get_record("research_insight_runs", cache_id)
            if run is not None:
                same_prompt = run.get("prompt_version", LEGACY_PROMPT) == PROMPT_VERSION
                if same_prompt and run.get("validator_version", LEGACY_VALIDATOR) == VALIDATOR_VERSION:
                    counts["cached"] += 1
                    continue
                key = run.get("response_key")
                if same_prompt and key and ctx.objects.exists(key):
                    try:
                        proposals, rows, reasons = _check(ctx, doc, version, url, passages,
                                                          json.loads(ctx.objects.get(key)))
                        added, withdrawn = _record(ctx, cache_id, doc, proposals, rows, reasons, key, run,
                                                   revalidated_at=utcnow())
                    except ValueError as exc:
                        counts["failed"] += 1
                        print(f"  insights    ERROR    document={doc.id} revalidate {type(exc).__name__}: "
                              f"{str(exc)[:300]}", flush=True)
                        continue
                    counts["revalidated"] += 1
                    counts["insights"] += added
                    print(f"  insights    REVALID  document={doc.id} batch={cache_id[:12]} accepted={len(rows)} "
                          f"added={added} withdrawn={withdrawn} rejected={len(proposals) - len(rows)}"
                          + (" reasons=" + ",".join(f"{k}:{v}" for k, v in reasons.items()) if reasons else ""),
                          flush=True)
                    continue
                if refresh_stale is None or (refresh_stale and doc.id not in refresh_stale):
                    counts["stale"] += 1
                    stale_docs[doc.id] += 1
                    continue
            previous = ctx.store.get_record("research_insight_errors", cache_id) or {}
            inputs = {"instructions": INSTRUCTIONS, "companies": companies, "indicators": indicators,
                      "evidence": [{"chunk_id": c.id, "text": c.text, "page": c.page_no,
                                    "section_path": c.section_path, "subject_hint": c.inherited_entity_id}
                                   for c in batch]}
            tasks.append((cache_id, doc, version, url, passages, inputs,
                          int(previous.get("attempts", 1 if previous else 0)), run))
    if stale_docs:
        print(f"  insights    STALE    batches={sum(stale_docs.values())} documents={len(stale_docs)} "
              f"no_cached_answer (re-read needs a model call: --refresh-stale [DOC_ID ...])", flush=True)
    if on_progress and counts["revalidated"]:
        on_progress(dict(counts))

    def request(inputs):
        try:
            return ctx.llm.complete(VERSION, inputs, contains_internal_data=False)
        except (TimeoutError, URLError):
            return ctx.llm.complete(VERSION, inputs, contains_internal_data=False)

    with ThreadPoolExecutor(max_workers=max(1, min(4, workers))) as pool:
        futures = {pool.submit(request, task[5]): task
                   for task in tasks}
        for future in as_completed(futures):
            cache_id, doc, version, url, passages, inputs, attempts, old = futures[future]
            reasons, response_key = Counter(), None
            try:
                response = future.result()
                response_key = _store_response(ctx, inputs, response)
                proposals, rows, reasons = _check(ctx, doc, version, url, passages, response)
                if proposals and not rows and old is None:
                    raise ValueError("all proposals failed evidence checks")
                # A refreshed stale batch keeps its earlier cards; they came from another answer.
                added, _ = _record(ctx, cache_id, doc, proposals, rows, reasons, response_key, old, withdraw=False)
                counts["insights"] += added
            except Exception as exc:
                counts["failed"] += 1
                attempts += 1
                error = {"document_id": doc.id, "file_version_id": doc.file_version_id,
                         "error_type": type(exc).__name__, "message": str(exc)[:300],
                         "rejected_reasons": dict(reasons), "attempts": attempts, "attempted_at": utcnow(),
                         "response_key": response_key}
                ctx.store.put_record("research_insight_errors", cache_id, error)
                print(f"  insights    ERROR    document={doc.id} attempt={attempts}/{MAX_ATTEMPTS} "
                      f"{error['error_type']}: {error['message']}"
                      + (" reasons=" + ",".join(f"{k}:{v}" for k, v in reasons.items()) if reasons else ""),
                      flush=True)
                if attempts >= MAX_ATTEMPTS and old is None and not isinstance(exc, (TimeoutError, URLError)):
                    # Same answer twice: record the batch as read with no cards instead of paying again each run.
                    # The raw answer stays linked, so a later validator version can still re-check it.
                    ctx.store.put_record("research_insight_runs", cache_id, {
                        "document_id": doc.id, "file_version_id": doc.file_version_id, "ids": [],
                        "response_ids": [], "response_key": response_key,
                        "validator_version": VALIDATOR_VERSION, "prompt_version": PROMPT_VERSION,
                        "finished_at": utcnow(), "rejected": sum(reasons.values()),
                        "rejected_reasons": dict(reasons), "gave_up": error["message"]})
            if on_progress:
                on_progress(dict(counts))
    return counts


def run(ctx, *, on_progress=None):
    return generate_all(ctx, workers=ctx.settings.get("runtime", {}).get("llm_workers", 4),
                        on_progress=on_progress)


def main():
    from mi.pipeline import build_context

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--refresh-stale", nargs="*", metavar="DOC_ID",
                        help="re-request stale batches without a cached answer (model calls); no ID = all documents")
    args = parser.parse_args()
    ctx = build_context(dry_run=False, state_dir=args.state_dir)
    try:
        print("  insights START", flush=True)
        counts = generate_all(ctx, workers=args.workers,
                              refresh_stale=None if args.refresh_stale is None else set(args.refresh_stale),
                              on_progress=lambda result: print("  insights LINKS " +
                                  " ".join(f"{k}={v}" for k, v in result.items()), flush=True))
        print("  insights DONE " + " ".join(f"{k}={v}" for k, v in counts.items()), flush=True)
        print(json.dumps(counts))
        return 1 if counts["failed"] else 0
    finally:
        ctx.store.close()


if __name__ == "__main__":
    raise SystemExit(main())
