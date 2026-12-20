"""Read public publisher pages and extract real links before model selection."""

from concurrent.futures import ThreadPoolExecutor
import re
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup

from mi.intake.intake import normalise_url
from mi.intake.source_registry import lookup
from mi.retrieval.fetcher import PublicRedirects

_AGENT = "MarketIntelligencePilot"
_YEAR = re.compile(r"(?<!\d)(20[2-9]\d)(?!\d)")


def _read(opener, url, limit):
    with opener.open(Request(url, headers={"User-Agent": _AGENT}), timeout=10) as result:
        data = result.read(limit + 1)
        if len(data) > limit:
            raise ValueError("publisher page exceeds discovery size limit")
        return data, result.geturl()


def _publisher_links(ctx, entry):
    url = normalise_url(entry["url"])
    publisher = lookup(ctx, url)
    parts = urlsplit(url)
    if not publisher or publisher.access != "free" or parts.scheme != "https" or parts.port:
        raise ValueError("discovery requires a registered public HTTPS source")
    opener = build_opener(PublicRedirects(ctx, url))
    rules = RobotFileParser()
    try:
        raw, _ = _read(opener, f"https://{parts.hostname}/robots.txt", 256_000)
        rules.parse(raw.decode("utf-8", errors="replace").splitlines())
        if not rules.can_fetch(_AGENT, url):
            raise ValueError("publisher robots rules disallow discovery")
    except HTTPError as exc:
        if exc.code not in {404, 410}:
            raise

    raw, page_url = _read(opener, url, 4_000_000)
    soup = BeautifulSoup(raw, "html.parser")
    items = {}
    for link in soup.select("a[href], a[data-href]"):
        href = link.get("href") or link.get("data-href")
        if not href:
            continue
        try:
            target = normalise_url(urljoin(page_url, href))
            target_parts = urlsplit(target)
            source = lookup(ctx, target)
        except ValueError:
            continue
        if not source or source.access != "free" or target_parts.scheme != "https" or target_parts.port:
            continue
        if target_parts.hostname == parts.hostname and rules.mtime() and not rules.can_fetch(_AGENT, target):
            continue
        title = " ".join(link.stripped_strings)
        path = unquote(target_parts.path)
        if not (path.lower().endswith(".pdf") or "/report/download/" in path.lower()
                or (path.lower().endswith(".ashx") and re.search(r"report|báo cáo|pdf", title, re.I))):
            continue
        period = entry.get("period")
        if not period and entry["report_type"] == "annual_report":
            years = _YEAR.findall(f"{title} {path}")
            period = f"FY{years[0]}" if years else None
        items.setdefault(target, {
            "url": target, "title": (title or path.rsplit("/", 1)[-1])[:180],
            "company_id": entry["company_id"], "report_type": entry["report_type"],
            "period": period, "source_id": source.domain, "discovery_url": page_url,
        })
    return list(items.values())


def discover(ctx):
    entries = ctx.settings.get("collector", {}).get("entry_pages", [])

    def read(entry):
        try:
            links = _publisher_links(ctx, entry)
            return links, {"url": entry["url"], "outcome": "read", "links_found": len(links)}
        except (HTTPError, URLError, OSError, ValueError) as exc:
            return [], {"url": entry["url"], "outcome": "error",
                        "error": str(exc) or type(exc).__name__}

    links, pages = {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for found, page in pool.map(read, entries):
            pages.append(page)
            for row in found:
                links.setdefault(row["url"], row)
    return list(links.values()), pages
