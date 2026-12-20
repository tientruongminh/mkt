"""Publication dates for collected links, by fixed rules and no model call.

Sources, best first:
  page        - the article's own metadata (article:published_time, JSON-LD datePublished, <time datetime>)
  url         - a date written in the address (/2026/09/, 20250425, 03.02.2026)
  pdf_text    - a dateline on page 1-2 of a PDF ("Hà Nội, ngày 28 tháng 3 năm 2026", "March 28, 2026")
  pdf_meta    - the PDF's CreationDate / ModDate
  http_header - the server's Last-Modified header when the PDF was downloaded
A link with none keeps no date; the UI then shows when it was found instead.

Only the standard library is imported at module level, so the UI export can load this file by path.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import calendar
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

_AGENT = "MarketIntelligencePilot"
_HEAD_BYTES = 600_000          # dates live in <head> or near the top of the article

_Y = r"(20[12]\d)"
_URL_PATTERNS = (
    # /2026/03/31/ or /2026/3/31/
    (re.compile(_Y + r"/(\d{1,2})/(\d{1,2})(?=/)"), "ymd", "day"),
    # 20250425, 2025-04-25, 2025_04_25
    (re.compile(r"(?<!\d)" + _Y + r"[-_.]?(\d{2})[-_.]?(\d{2})(?!\d)"), "ymd", "day"),
    # 03.02.2026, 03-02-2026, 11062026
    (re.compile(r"(?<!\d)(\d{2})[-_.]?(\d{2})[-_.]?" + _Y + r"(?!\d)"), "dmy", "day"),
    # /2026/09/ (WordPress upload folders): month only
    (re.compile(r"/" + _Y + r"/(\d{1,2})(?=/)"), "ym", "month"),
)


def _valid(year, month, day=1):
    try:
        value = date(int(year), int(month), int(day))
    except ValueError:
        return None
    today = datetime.now(timezone.utc).date()
    return value if date(2010, 1, 1) <= value <= today + timedelta(days=1) else None


def from_url(url):
    """Date written in the URL path, or None. Returns {published_at, published_precision, published_source}.

    Two full dates far apart ("tu-01012024-den-31122024") describe a reporting period, not a
    publication day, so the URL then gives no date.
    """
    path = unquote(urlsplit(url or "").path)
    days, month = [], None
    for pattern, order, precision in _URL_PATTERNS:
        for match in pattern.finditer(path):
            parts = match.groups()
            if order == "ymd":
                value = _valid(*parts)
            elif order == "dmy":
                value = _valid(parts[2], parts[1], parts[0])
            else:
                value = _valid(parts[0], parts[1])
            if value and precision == "day":
                days.append(value)
            elif value and month is None:
                month = value
    if days:
        if (max(days) - min(days)).days > 31:
            return None
        return {"published_at": days[0].isoformat(), "published_precision": "day", "published_source": "url"}
    if month:
        return {"published_at": month.isoformat(), "published_precision": "month", "published_source": "url"}
    return None


_META_KEYS = ("article:published_time", "og:published_time", "og:article:published_time", "datepublished",
              "pubdate", "publishdate", "publish-date", "publish_date", "article.published", "parsely-pub-date",
              "dc.date", "dc.date.issued", "dcterms.created", "dcterms.issued", "date", "created")
_ISO = re.compile(r"(20[12]\d)-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?)?")
_DMY = re.compile(r"(?<!\d)(\d{1,2})/(\d{1,2})/(20[12]\d)(?:[ ,-]+(\d{1,2}):(\d{2}))?")


def _parse(text):
    """ISO or Vietnamese dd/mm/yyyy text to (iso string, precision), or None."""
    text = (text or "").strip()
    match = _ISO.search(text)
    if match:
        year, month, day, hour, minute, second, zone = match.groups()
        if not _valid(year, month, day):
            return None
        if hour is None:
            return f"{year}-{month}-{day}", "day"
        if zone in (None, ""):
            zone = "+07:00"       # Vietnamese sites write local time without a zone
        elif zone == "Z":
            zone = "+00:00"
        elif ":" not in zone:
            zone = zone[:3] + ":" + zone[3:]
        return f"{year}-{month}-{day}T{hour}:{minute}:{second or '00'}{zone}", "datetime"
    match = _DMY.search(text)
    if match:
        day, month, year, hour, minute = match.groups()
        if not _valid(year, month, day):
            return None
        stamp = f"{year}-{int(month):02d}-{int(day):02d}"
        if hour is not None and int(hour) < 24:
            return f"{stamp}T{int(hour):02d}:{minute}:00+07:00", "datetime"
        return stamp, "day"
    return None


def from_html(raw):
    """Publication date from page metadata, or None."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(raw, "html.parser")
    found = []
    for tag in soup.find_all("meta"):
        key = (tag.get("property") or tag.get("name") or tag.get("itemprop") or "").strip().lower()
        if key in _META_KEYS and tag.get("content"):
            found.append((_META_KEYS.index(key), tag["content"]))
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except ValueError:
            continue
        stack = [data]
        while stack:
            item = stack.pop()
            if isinstance(item, list):
                stack.extend(item)
            elif isinstance(item, dict):
                if isinstance(item.get("datePublished"), str):
                    found.append((3, item["datePublished"]))
                stack.extend(value for value in item.values() if isinstance(value, (list, dict)))
    for tag in soup.find_all("time"):
        if tag.get("datetime"):
            found.append((len(_META_KEYS), tag["datetime"]))
            break
    for _, text in sorted(found, key=lambda row: row[0]):
        parsed = _parse(text)
        if parsed:
            return {"published_at": parsed[0], "published_precision": parsed[1], "published_source": "page"}
    return None


def _fetch_head(url, timeout):
    from urllib.request import HTTPRedirectHandler, Request, build_opener
    from mi.retrieval.public_url import check_public_url

    class _Redirects(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            check_public_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    check_public_url(url)
    request = Request(url, headers={"User-Agent": _AGENT, "Accept": "text/html"})
    with build_opener(_Redirects()).open(request, timeout=timeout) as response:
        if "html" not in (response.headers.get("Content-Type") or "").lower():
            return None
        return response.read(_HEAD_BYTES)


def _rules(host, timeout):
    """robots.txt rules for a host, or None when it has none (allowed, as for any crawler)."""
    from urllib.robotparser import RobotFileParser

    try:
        raw = _fetch_robots(host, timeout)
    except Exception:
        return None
    if raw is None:
        return None
    rules = RobotFileParser()
    rules.parse(raw.splitlines())
    return rules


def _fetch_robots(host, timeout):
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    try:
        with urlopen(Request(f"https://{host}/robots.txt", headers={"User-Agent": _AGENT}), timeout=timeout) as r:
            return r.read(256_000).decode("utf-8", errors="replace")
    except HTTPError as exc:
        if exc.code in (404, 410):
            return None
        raise


def _from_page(url, timeout):
    try:
        raw = _fetch_head(url, timeout)
    except Exception:
        return None
    if not raw:
        return None
    try:
        return from_html(raw)
    except Exception:
        return None


_RANK = {"page": 0, "url": 0, "pdf_text": 1, "pdf_meta": 2, "http_header": 3}
_VN = timezone(timedelta(hours=7))


def _found(value, precision, source):
    return {"published_at": value.isoformat(), "published_precision": precision, "published_source": source}


def from_http_header(value):
    """Last-Modified header as a Vietnamese calendar day, or None."""
    try:
        stamp = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    day = stamp.astimezone(_VN).date()
    return _found(day, "day", "http_header") if _valid(day.year, day.month, day.day) else None


def from_pdf_meta(metadata):
    """CreationDate (else ModDate) of a PDF ('D:20260328101010+07'00'' or ISO), or None."""
    for key in ("creationDate", "modDate", "CreationDate", "ModDate"):
        match = re.search(r"(20[12]\d)-?(\d{2})-?(\d{2})", str((metadata or {}).get(key) or ""))
        value = match and _valid(*match.groups())
        if value:
            return _found(value, "day", "pdf_meta")
    return None


_MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9,
           "oct": 10, "nov": 11, "dec": 12}
_MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
          r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?")
# (pattern, group order, precision); run on folded text (no accents, lower case, "đ" -> "d").
_TEXT_PATTERNS = (
    (re.compile(r"ngay\s+(\d{1,2})\s+thang\s+(\d{1,2})\s+nam\s+(20[12]\d)"), "dmy", "day"),
    (re.compile(r"(?<![\d/.-])(\d{1,2})\s?[/.-]\s?(\d{1,2})\s?[/.-]\s?(20[12]\d)(?!\d)"), "dmy", "day"),
    (re.compile(r"\b" + _MONTH + r"\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20[12]\d)(?!\d)"), "mdy", "day"),
    (re.compile(r"(?<!\d)(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r",?\s+(20[12]\d)(?!\d)"), "dmy", "day"),
    (re.compile(r"(?<!\d)(20[12]\d)-(\d{2})-(\d{2})(?!\d)"), "ymd", "day"),
    (re.compile(r"thang\s+(\d{1,2})\s*(?:/|-|nam)\s*(20[12]\d)(?!\d)"), "my", "month"),
    (re.compile(r"\b" + _MONTH + r",?\s+(20[12]\d)(?!\d)"), "my", "month"),
)
# A date right after these words is a reporting period, a licence date or the date of another
# document cited ("Decision No. 209/2025 dated 27 October 2025"), not the publication day.
_NOT_PUBLISHED = re.compile(r"\b(?:ket thuc|ended|ending|end of|den ngay|tai ngay|tu ngay|as at|as of|"
                            r"period|ky ke toan|for the year|from|to|cap ngay|cap lan|issued|thanh lap|"
                            r"established|dang ky|ngay sinh|hieu luc|effective|valid|den|tu|dated|"
                            r"so\s+[\w/.-]+\s+ngay)\W*$")
_DATELINE = re.compile(r"(?:,|\bdate|\bngay|ban hanh)\W*$")


def _fold(text):
    text = unicodedata.normalize("NFKD", (text or "").casefold().replace("đ", "d"))
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).split())


def _month_number(text):
    return int(text) if text.isdigit() else _MONTHS.get(text[:3])


def from_text(text):
    """Publication date written on the first pages of a document, or None.

    A dateline ("Hà Nội, ngày 28 tháng 3 năm 2026", "Date: 28/03/2026") wins; otherwise the latest
    day outside a reporting-period phrase; otherwise the latest month ("tháng 3/2026", "March 2026").
    """
    text = _fold(text)
    days, months, spans = [], [], []
    for pattern, order, precision in _TEXT_PATTERNS:
        for match in pattern.finditer(text):
            if precision == "month" and any(a <= match.start() < b for a, b in spans):
                continue                 # the month of a full date already read (or excluded)
            if precision == "day":
                spans.append(match.span())
            parts = match.groups()
            if order == "dmy":
                value = _valid(parts[2], _month_number(parts[1]) or 0, parts[0])
            elif order == "mdy":
                value = _valid(parts[2], _month_number(parts[0]) or 0, parts[1])
            elif order == "ymd":
                value = _valid(*parts)
            else:
                value = _valid(parts[1], _month_number(parts[0]) or 0)
            before = text[max(0, match.start() - 40):match.start()]
            if not value or _NOT_PUBLISHED.search(before):
                continue
            if precision == "month":
                months.append(value)
                continue
            strong = pattern is _TEXT_PATTERNS[0][0] or bool(_DATELINE.search(before))
            days.append((not strong, match.start(), value))
    if days:
        strong = [row for row in days if not row[0]]
        value = min(strong, key=lambda row: row[1])[2] if strong else max(row[2] for row in days)
        return _found(value, "day", "pdf_text")
    return _found(max(months), "month", "pdf_text") if months else None


def _day(published_at, precision=None):
    """Last calendar day a published_at value can mean (end of month for month precision), or None."""
    try:
        value = date.fromisoformat(str(published_at)[:10])
    except ValueError:
        return None
    if precision == "month":
        return value.replace(day=calendar.monthrange(value.year, value.month)[1])
    return value


def is_stale(item, cutoff):
    """True when the link's publication date is known and before `cutoff` (a date)."""
    day = _day(item.get("published_at"), item.get("published_precision")) if item.get("published_at") else None
    return bool(day and day < cutoff)


def age_days(item, today):
    day = _day(item.get("published_at"), item.get("published_precision")) if item.get("published_at") else None
    return None if day is None else max(0, (today - day).days)


def record(ctx, url, found):
    """Store a date on the URL's source_history row unless a better source already gave one.

    Order of trust: page = url > pdf_text > pdf_meta > http_header. Returns True when stored.
    """
    if not found or not url:
        return False
    from mi.intake.intake import normalise_url
    from mi.collector import history

    url = normalise_url(url)
    row = ctx.store.get_record("source_history", url) or history.observe(ctx, {"url": url})
    meta = row.get("metadata") or {}
    if row.get("published_at") and _RANK.get(meta.get("published_source") or "page", 0) <= _RANK[found["published_source"]]:
        return False
    row = dict(row, published_at=found["published_at"],
               metadata=dict(meta, **{key: found[key] for key in ("published_precision", "published_source")}))
    ctx.store.put_record("source_history", url, row)
    return True


def fill(ctx, links):
    """Add published_at to links that have none yet. Reads the store here; threads only use the network."""
    from mi.intake.intake import normalise_url

    options = ctx.settings.get("collector", {}).get("published_dates", {})
    if options.get("enabled", True) is False:
        return {"from_url": 0, "from_page": 0, "checked": 0}
    limit = max(0, int(options.get("fetch_limit", 40)))
    timeout = float(options.get("timeout_seconds", 8))
    pending, result = [], {}
    for item in links:
        try:
            url = normalise_url(item["url"])
        except (KeyError, TypeError, ValueError):
            continue
        old = ctx.store.get_record("source_history", url) or {}
        meta = old.get("metadata") or {}
        if old.get("published_at") and not item.get("published_at"):
            item.update(published_at=old["published_at"],         # a date found on an earlier run
                        **{key: meta[key] for key in ("published_precision", "published_source") if meta.get(key)})
        if not (item.get("published_at") or old.get("published_at")):
            guess = from_url(url)
            if guess:
                result[url] = guess
        if (not urlsplit(url).path.lower().endswith(".pdf") and not item.get("published_checked")
                and not meta.get("published_checked")):
            pending.append((item.get("search_kind") == "news", old.get("first_seen_at") or "~", url))
    # News first (their date decides whether they may be picked), then newest links ("~" sorts after
    # dates: never seen before) ahead of the old backlog.
    pending = list(dict.fromkeys(url for *_, url in sorted(pending, reverse=True)))[:limit]
    with ThreadPoolExecutor(max_workers=6) as pool:
        hosts = sorted({urlsplit(url).hostname for url in pending})
        robots = dict(zip(hosts, pool.map(lambda host: _rules(host, timeout), hosts)))
        allowed = [url for url in pending
                   if robots[urlsplit(url).hostname] is None or robots[urlsplit(url).hostname].can_fetch(_AGENT, url)]
        for url, found in zip(allowed, pool.map(lambda u: _from_page(u, timeout), allowed)):
            if found:
                result[url] = found
            else:
                result.setdefault(url, {})
            result[url]["published_checked"] = datetime.now(timezone.utc).isoformat()
    for item in links:
        try:
            url = normalise_url(item["url"])
        except (KeyError, TypeError, ValueError):
            continue
        if url in result:
            item.update(result[url])
    stats = {"from_url": sum(row.get("published_source") == "url" for row in result.values()),
             "from_page": sum(row.get("published_source") == "page" for row in result.values()),
             "checked": len(allowed)}
    print(f"  collection  DATES    pages_checked={stats['checked']} from_page={stats['from_page']} "
          f"from_url={stats['from_url']}", flush=True)
    return stats
