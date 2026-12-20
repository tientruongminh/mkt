"""Shared manifest and collector intake."""

from hashlib import sha256
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from mi.core.models import Document


def normalise_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if (parts.scheme not in {"http", "https"} or not parts.hostname
            or parts.username is not None or parts.password is not None
            or any(c.isspace() or c == "\\" for c in url.strip())):
        raise ValueError("expected an HTTP(S) URL without credentials")
    host = parts.hostname.encode("idna").decode("ascii").lower()
    if ":" in host:
        host = f"[{host}]"
    if parts.port and parts.port != {"http": 80, "https": 443}[parts.scheme]:
        host = f"{host}:{parts.port}"
    query = "&".join(part for part in parts.query.split("&")
                     if not unquote_plus(part.split("=")[0]).lower().startswith("utm_")
                     and unquote_plus(part.split("=")[0]).lower() not in {"fbclid", "gclid"})
    return urlunsplit((parts.scheme, host, parts.path or "/", query, ""))


def submit(ctx, url, *, how_found, submitted_by, claimed=None, is_internal=False):
    claims = dict(claimed or {})
    if url:
        claims.setdefault("url", url)
        url = normalise_url(url)
    identity = url or claims.get("original_path")
    if not identity:
        raise ValueError("submission requires a URL or local file")
    doc_id = "doc-" + sha256(f"{is_internal}:{identity}".encode()).hexdigest()[:24]
    for doc in ctx.store.all_documents():
        if doc.id == doc_id:
            ctx.log.record("intake", doc.id, "repeat_submission", how_found,
                           actor=submitted_by, claimed=claims)
            return doc
    doc = Document(id=doc_id, url=url, how_found=how_found, submitted_by=submitted_by,
                   claimed=claims, is_internal=is_internal)
    ctx.store.add_document(doc)
    ctx.log.record("intake", doc.id, "submitted", how_found, actor=submitted_by)
    return doc
