"""Retrieve originals and link distinct content versions to the same document."""

from dataclasses import asdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import pymupdf

from mi.core.models import FileVersion
from mi.collector import history
from mi.intake import artifacts
from mi.intake.intake import normalise_url
from mi.intake.source_registry import lookup
from mi.retrieval.public_url import check_public_url

_MAX_BYTES = 256 * 1024 * 1024
_BLOCKED_PAGE = re.compile(
    r"<title[^>]*>\s*(?:access denied|just a moment|log[ -]?in|sign[ -]?in|"
    r"page not found|404\b|forbidden|captcha|subscribe to continue)", re.I,
)


class RetrievalError(ValueError):
    pass


_PERMANENT_HTTP = {404, 410}
_TRANSIENT = re.compile(r"timed? ?out|timeout|temporar|connection (?:reset|refused|aborted)|"
                        r"remote end closed|name resolution|getaddrinfo|ssl", re.I)


def classify_failure(reason, retry_after_seconds=None):
    """('permanent' | 'transient' | 'other', retry after in seconds or None) for a retrieval error.

    permanent: HTTP 404/410, not retried. transient: timeouts, connection errors, HTTP 429/5xx,
    retried after the server's Retry-After when given. other: content problems, usual back-off.
    """
    text = str(reason or "")
    match = re.search(r"(?:http_|HTTP Error )(\d{3})", text)
    code = int(match.group(1)) if match else None
    if code in _PERMANENT_HTTP:
        return "permanent", None
    if code == 429 or (code and code >= 500) or (code is None and _TRANSIENT.search(text)):
        return "transient", retry_after_seconds
    return "other", None


def _retry_after(headers):
    """Seconds from a Retry-After header (delta or HTTP date), or None."""
    value = headers.get("Retry-After") if headers is not None else None
    if not value:
        return None
    if value.strip().isdigit():
        return int(value.strip())
    try:
        return max(0, int((parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds()))
    except (TypeError, ValueError):
        return None


def _note_retry_after(ctx, url, exc):
    """Keep the server's Retry-After so history.checked schedules the retry by it."""
    seconds = _retry_after(getattr(exc, "headers", None))
    if seconds is None or not url:
        return
    row = ctx.store.get_record("source_history", url)
    if row is not None:
        ctx.store.put_record("source_history", url, dict(row, retry_after_seconds=seconds))


class PublicRedirects(HTTPRedirectHandler):
    def __init__(self, ctx, origin, *, allow_public_redirects=False):
        self.ctx = ctx
        self.origin = urlsplit(origin).hostname
        self.allow_public_redirects = allow_public_redirects

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = normalise_url(newurl)
        if self.allow_public_redirects:
            check_public_url(target)
        source = lookup(self.ctx, target)
        if source and source.access != "free":
            raise RetrievalError("redirect_to_restricted_source")
        if not source and urlsplit(target).hostname != self.origin and not self.allow_public_redirects:
            raise RetrievalError("redirect_to_unregistered_source")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(ctx, doc) -> tuple[dict, bool]:
    claims = doc.claimed
    archived = claims.get("original_path")
    last_modified = None
    if archived:
        with Path(archived).open("rb") as stream:
            data = stream.read(_MAX_BYTES + 1)
        raw_url = claims.get("final_url") or doc.url
        final_url = normalise_url(raw_url) if raw_url else None
        content_type = ("text/html" if doc.how_found == "public_upload"
                        and Path(archived).suffix.lower() in {".html", ".htm"} else "application/pdf")
    else:
        searched = bool(ctx.store.get_record("web_search_sources", doc.url))
        if searched:
            check_public_url(doc.url)
        opener = build_opener(PublicRedirects(ctx, doc.url, allow_public_redirects=searched))
        try:
            with opener.open(Request(doc.url, headers={"User-Agent": "MarketIntelligencePilot/1.0"}),
                             timeout=30) as response:
                data = response.read(_MAX_BYTES + 1)
                final_url = normalise_url(response.geturl())
                content_type = response.headers.get_content_type()
                last_modified = response.headers.get("Last-Modified")
        except HTTPError as exc:
            _note_retry_after(ctx, doc.url, exc)
            raise

    if not data or len(data) > _MAX_BYTES:
        raise RetrievalError("empty_original" if not data else "original_too_large")
    digest = sha256(data).hexdigest()
    if archived:
        if claims.get("sha256") and digest != claims["sha256"].lower():
            raise RetrievalError("manifest_hash_mismatch")
        if claims.get("bytes") and len(data) != int(claims["bytes"]):
            raise RetrievalError("manifest_byte_count_mismatch")

    page_count = None
    if b"%PDF-" in data[:1024]:
        content_type = "application/pdf"
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            page_count = pdf.page_count
            if pdf.needs_pass or not page_count:
                raise RetrievalError("pdf_empty_or_encrypted")
            if archived and claims.get("pages") and page_count != int(claims["pages"]):
                raise RetrievalError("manifest_page_count_mismatch")
    elif content_type in {"text/html", "application/xhtml+xml"}:
        if _BLOCKED_PAGE.search(data[:65536].decode("utf-8", errors="replace")):
            raise RetrievalError("access_interstitial")
        if doc.url and urlsplit(doc.url).path.lower().endswith(".pdf"):
            raise RetrievalError("expected_pdf_received_html")
    else:
        raise RetrievalError("unsupported_original")

    # HTML chrome changes must not invalidate evidence or trigger paid extraction.
    content_digest = digest
    if content_type in {"text/html", "application/xhtml+xml"}:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(data, "html.parser")
        for node in soup(["script", "style", "noscript", "nav", "footer"]):
            node.decompose()
        body = soup.find("main") or soup.find("article") or soup.body or soup
        clean = " ".join(body.stripped_strings)
        if len(clean) >= 200:
            content_digest = sha256(clean.encode("utf-8")).hexdigest()
    prior = ctx.store.get_record("file_versions", doc.file_version_id) if doc.file_version_id else None
    if prior and (prior.get("content_sha256") or prior.get("sha256")) == content_digest:
        if doc.url:
            history.checked(ctx, doc.url, "unchanged", sha256=digest, content_sha256=content_digest,
                            document_id=doc.id, version_id=doc.file_version_id)
        return prior, False
    original_key = f"originals/{digest}"
    artifacts.put_once(ctx.objects, original_key, data)
    original = FileVersion(doc.id, original_key, digest, content_type, final_url)
    if archived and claims.get("downloaded_at_utc"):
        original.fetched_at = datetime.fromisoformat(claims["downloaded_at_utc"])
    version_id = f"{doc.id}-{digest}"
    changed = doc.file_version_id != version_id
    version = ctx.store.get_record("file_versions", version_id)
    if version is None:
        version = asdict(original) | {
            "id": version_id, "version_id": version_id,
            "byte_count": len(data), "page_count": page_count, "content_sha256": content_digest,
            "previous_version_id": doc.file_version_id,
            "url": doc.url, "publisher": claims.get("publisher") or doc.publisher,
            "published": claims.get("published") or claims.get("publication_date"),
            "focus_period": claims.get("focus_period") or claims.get("period"),
            "language": claims.get("language"), "is_internal": doc.is_internal,
            "http_last_modified": last_modified,
        }
        ctx.store.put_record("file_versions", version_id, version)
        if last_modified and content_type == "application/pdf" and doc.url and not doc.is_internal:
            from mi.collector.published import from_http_header, record
            record(ctx, doc.url, from_http_header(last_modified))
    # Index exact content across URLs; retain aliases without re-extracting copies.
    index_key = ("internal:" if doc.is_internal else "public:") + content_type + ":" + content_digest
    duplicate = ctx.store.get_record("content_index", index_key)
    if not duplicate:
        for existing in ctx.store.all_documents():
            if existing.id == doc.id or existing.is_internal != doc.is_internal or not existing.file_version_id:
                continue
            old = ctx.store.get_record("file_versions", existing.file_version_id) or {}
            if old.get("mime_type") == content_type and (old.get("content_sha256") or old.get("sha256")) == content_digest:
                duplicate = {"document_id": existing.id, "version_id": existing.file_version_id}
                ctx.store.put_record("content_index", index_key, duplicate)
                break
    if duplicate and duplicate["document_id"] != doc.id:
        canonical = next((d for d in ctx.store.all_documents() if d.id == duplicate["document_id"]), None)
        if canonical and canonical.file_version_id == duplicate["version_id"]:
            version["duplicate_of_document_id"] = canonical.id
            ctx.store.put_record("file_versions", version_id, version)
    if not version.get("duplicate_of_document_id"):
        ctx.store.put_record("content_index", index_key, {"document_id": doc.id, "version_id": version_id})
    doc.file_version_id = version_id
    if doc.url:
        history.checked(ctx, doc.url, "duplicate" if version.get("duplicate_of_document_id") else
                        ("changed" if prior else "new"), sha256=digest, content_sha256=content_digest,
                        document_id=doc.id, version_id=version_id, final_url=final_url,
                        duplicate_of_document_id=version.get("duplicate_of_document_id"))
    return version, changed
