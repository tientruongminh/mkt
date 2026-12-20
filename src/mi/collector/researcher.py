"""Rank observed links rather than asking the model to invent URLs."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from hashlib import sha256
import re
from urllib.parse import unquote, urlsplit
from urllib.error import HTTPError, URLError

from mi.collector import web_discovery, history, published
from mi.core.llm import WebSearchError
from mi.intake.intake import normalise_url
from mi.core.status import DocStatus, SourceType, ValueType


def discovered_companies(ctx, known_ids):
    """Rotate current public discoveries using their least recent search time."""
    limit = max(0, int(ctx.settings.get("collector", {}).get("max_discovered_companies", 4)))
    documents = {doc.id: doc for doc in ctx.store.all_documents()}
    companies = {}
    ready = {DocStatus.ACCEPTED, DocStatus.MAPPED, DocStatus.VERIFIED, DocStatus.PUBLISHED}
    for row in ctx.store.records("research_insights"):
        company_id, name = row.get("company_id"), row.get("company_name")
        doc = documents.get(row.get("document_id"))
        if (not isinstance(company_id, str) or not company_id.startswith("discovered-")
                or company_id in known_ids or not isinstance(name, str) or not name.strip()
                or row.get("status") not in {"under_review", "approved"} or not doc
                or doc.is_internal or doc.how_found == "internal"
                or doc.source_type == SourceType.INTERNAL or doc.value_type == ValueType.INTERNAL
                or doc.file_version_id != row.get("file_version_id")):
            continue
        if doc.status not in ready and not (
                doc.status == DocStatus.HELD and set(doc.reason_codes) == {"subject_requires_review"}):
            continue
        version = ctx.store.get_record("file_versions", doc.file_version_id)
        if not version or version.get("is_internal"):
            continue
        companies.setdefault(company_id, {"id": company_id, "name": name.strip()})
    searched = {}
    for row in ctx.store.records("web_search_queries"):
        company_id, timestamp = row.get("company_id"), row.get("searched_at")
        if company_id in companies and isinstance(timestamp, str):
            searched[company_id] = max(searched.get(company_id, ""), timestamp)
    ordered = sorted(companies, key=lambda company_id: (searched.get(company_id, ""), company_id))
    return [companies[company_id] for company_id in ordered[:limit]]


NEWS_INSTRUCTION = ("Chỉ lấy bài báo, thông cáo báo chí đăng trong khoảng thời gian trên, ưu tiên báo tiếng Việt "
                    "(CafeF, VnExpress, VietnamBiz, Thời báo Ngân hàng, Tuổi Trẻ, Thanh Niên...). "
                    "Không lấy bài cũ hơn mốc ngày. Ghi rõ ngày đăng từng bài và trích dẫn URL nguồn.")
REPORT_INSTRUCTION = "Find public primary reports (annual reports, financial statements, credit ratings). Cite the source URLs."


def _vn_date(value):
    return value.strftime("%d/%m/%Y")


def query_plan(ctx, watchlist):
    """One report query and one dated Vietnamese news query per company, plus market-wide news.

    News queries ask only for articles since {since} = news_lookback_days ago (default: twice the
    run interval, so a skipped or late run still leaves no gap between two editions).
    """
    collector = ctx.settings.get("collector", {})
    now = datetime.now(timezone(timedelta(hours=7)))      # dates in the query are read as Vietnamese dates
    interval = max(1, int(collector.get("run_interval_days", 3)))
    lookback = max(1, int(collector.get("news_lookback_days", 2 * interval)))
    since = now - timedelta(days=lookback)
    configured = collector.get("search_queries")
    if configured is not None:
        return [{"company_id": "other", "indicator_ids": [], "kind": "news", "instruction": NEWS_INSTRUCTION,
                 "query": query.replace("{since}", since.date().isoformat()).replace("{today}", now.date().isoformat())}
                for query in configured if isinstance(query, str) and query.strip()]
    period = f"từ ngày {_vn_date(since)} đến ngày {_vn_date(now)}"
    years = f"{now.year - 1} {now.year}"
    plan = []
    companies = watchlist["companies"] + discovered_companies(ctx, {row["id"] for row in watchlist["companies"]})
    for company in companies:
        indicators = list(ctx.reference.indicators.values())
        plan.append({"company_id": company["id"], "indicator_ids": [item.id for item in indicators], "kind": "report",
                     "instruction": REPORT_INSTRUCTION,
                     "query": company["name"] + ("" if "vietnam" in company["name"].lower() else " Vietnam")
                              + " annual report financial statements credit rating " + years})
        plan.append({"company_id": company["id"], "indicator_ids": [], "kind": "news", "instruction": NEWS_INSTRUCTION,
                     "query": f"Tin tức {company['name']} {period}: lợi nhuận, nợ xấu, giải ngân, "
                              f"sản phẩm mới, hợp tác, nhân sự"})
    for theme in ("công ty tài chính tiêu dùng Việt Nam: thị phần, kết quả kinh doanh, công ty mới gia nhập",
                  "quy định mới của Ngân hàng Nhà nước về cho vay tiêu dùng, công ty tài chính"):
        plan.append({"company_id": "other", "indicator_ids": [], "kind": "news", "instruction": NEWS_INSTRUCTION,
                     "query": f"Tin tức {theme} {period}"})
    return plan


def _spread_by_company(rows):
    """Take the first relevant report per target before taking a second."""
    counts = Counter()
    ranked = []
    for row in rows:
        company = row.get("company_id")
        ranked.append((counts[company], row))
        counts[company] += 1
    return [row for _, row in sorted(ranked, key=lambda item: item[0])]


CORE_COMPANIES = {"hc", "fe", "hds", "mc"}
_REPORT = re.compile(r"annual[ -_]?report|bao[ -_]?cao[ -_]?thuong[ -_]?nien|bctn|financial[ -_]?statement|"
                     r"bao[ -_]?cao[ -_]?tai[ -_]?chinh|bctc|rating|xep[ -_]?hang|sustainability|ket[ -_]?qua[ -_]?kinh[ -_]?doanh|results", re.I)
_FIGURES = re.compile(r"loi[ -_]?nhuan|profit|no[ -_]?xau|npl|du[ -_]?no|giai[ -_]?ngan|disburse|loan|tang[ -_]?truong|"
                      r"growth|doanh[ -_]?thu|revenue|von[ -_]?dieu[ -_]?le|ty[ -_]?dong|billion|trillion", re.I)
_LANGUAGE = re.compile(r"(?<=/)(?:vi|vn|en|vi-vn|en-us|en-gb)(?=/)|[-_](?:vi|vn|en|eng|vie)(?=[./_-]|$)", re.I)


def _fold(text):
    from mi.reference.entities import folded
    return folded(text or "")


_COPY = re.compile(r"(?:[-_ ]\(?\d\)?|[-_ ]copy|\(\d\))(?=\.[a-z0-9]{2,5}$)")


def _variant_key(url):
    """Same document under another address: same host and path once language markers and
    copy suffixes ("-1", "(1)", "_copy" before the extension) are removed."""
    parts = urlsplit(url)
    path = _LANGUAGE.sub("", unquote(parts.path).lower())
    path = _COPY.sub("", path)
    return parts.netloc.lower().removeprefix("www."), re.sub(r"/+", "/", path)


def _head_size(url, timeout=8):
    """Content-Length from a HEAD request, or None. Network only (safe to call from threads)."""
    from urllib.request import Request, urlopen
    from mi.retrieval.public_url import check_public_url
    try:
        check_public_url(url)
        with urlopen(Request(url, method="HEAD", headers={"User-Agent": "MarketIntelligencePilot"}), timeout=timeout) as r:
            size = r.headers.get("Content-Length")
            return int(size) if size and size.isdigit() else None
    except Exception:
        return None


def _host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def known_copies(ctx):
    """What stored documents look like, to spot a copy without downloading it.

    variants: addresses once copy suffixes are removed; sizes: byte size -> [(host, report key)].
    """
    documents = {doc.id: doc for doc in ctx.store.all_documents()}
    sizes = {}
    for row in ctx.store.records("file_versions"):
        doc = documents.get(row.get("document_id"))
        if not row.get("byte_count") or not doc:
            continue
        url = doc.url or row.get("url") or ""
        sizes.setdefault(row["byte_count"], []).append(
            (_host(url), report_key(doc.claimed.get("company_id"), url, doc.claimed.get("title"))))
    return {"variants": {_variant_key(doc.url) for doc in documents.values() if doc.url},
            "sizes": sizes, "probed": {}, "copies": set()}


def same_size_copy(row, size, sizes):
    """A stored file of the same byte size is a copy only if it also has the same host or report key."""
    matches = sizes.get(size) if size else None
    if not matches:
        return None
    key = report_key(row.get("company_id"), row["url"], row.get("title"))
    host = _host(row["url"])
    return any(other_host == host or (key and other_key == key) for other_host, other_key in matches)


def pick_new(ctx, ordered, limit, known=None):
    """Take `limit` links that are not copies of documents already read.

    A copy is found without downloading it: same address once copy suffixes are removed, or the
    same byte size as a stored file (HEAD request) together with the same host or report key.
    A size match alone is only a suspicion and the link stays. Copies are marked in the link
    history so later runs skip them too.
    """
    known = known or known_copies(ctx)
    fresh, copies = [], []
    for row in ordered:
        (copies if _variant_key(row["url"]) in known["variants"] else fresh).append(row)
    probe = [row for row in fresh[:max(4 * limit, 8)] if row["url"] not in known["probed"]]
    with ThreadPoolExecutor(max_workers=6) as pool:
        known["probed"].update(zip((row["url"] for row in probe), pool.map(_head_size, [row["url"] for row in probe])))
    picked = []
    for row in fresh:
        if len(picked) >= limit:
            break
        size = known["probed"].get(row["url"])
        verdict = same_size_copy(row, size, known["sizes"])
        if verdict:
            copies.append(row)
            continue
        if verdict is False:
            print(f"  collection  SUSPECT  same_size={size} kept=1 {row['url']}", flush=True)
        picked.append(row)
    for row in copies:
        if row["url"] not in known["copies"]:
            known["copies"].add(row["url"])
            history.observe(ctx, row | {"likely_duplicate": True})
    print(f"  collection  DEDUP    copies_skipped={len(copies)} picked={len(picked)}", flush=True)
    return picked


DEFAULT_SLOTS = {"news": 0.5, "report": 0.35, "gap": 0.15}


def slot_quota(slots, limit):
    """Links per stream: shares of `limit`, rounded by largest remainder so they add up to `limit`."""
    shares = {kind: max(0.0, float(share)) for kind, share in (slots or DEFAULT_SLOTS).items()}
    total = sum(shares.values()) or 1.0
    raw = {kind: limit * share / total for kind, share in shares.items()}
    quota = {kind: int(value) for kind, value in raw.items()}
    for kind in sorted(raw, key=lambda k: (quota[k] - raw[k], -shares[k], k))[:max(0, limit - sum(quota.values()))]:
        quota[kind] += 1
    return quota


def pick_slots(ctx, streams, quota, limit, pick=None):
    """Fill each stream's slots, then give empty slots to the other streams (largest share first).

    streams: {"news"|"report"|"gap": ranked rows}. A row in two streams is picked once.
    """
    if pick is None:
        known = known_copies(ctx)
        pick = lambda rows, count: pick_new(ctx, rows, count, known)   # noqa: E731
    taken, chosen = set(), {kind: [] for kind in streams}

    def take(kind, count):
        rows = [row for row in streams.get(kind, []) if row["url"] not in taken]
        got = pick(rows, count) if count > 0 and rows else []
        taken.update(row["url"] for row in got)
        chosen.setdefault(kind, []).extend(got)

    for kind in ("news", "gap", "report"):
        take(kind, quota.get(kind, 0))
    for kind in sorted(streams, key=lambda k: -quota.get(k, 0)):
        take(kind, limit - sum(len(rows) for rows in chosen.values()))
    return chosen


_KINDS = (("annual", re.compile(r"annual[ -_]?report|thuong[ -_]?nien|bctn", re.I)),
          ("statements", re.compile(r"financial[ -_]?statement|bao[ -_]?cao[ -_]?tai[ -_]?chinh|bctc", re.I)),
          ("rating", re.compile(r"rating|xep[ -_]?hang", re.I)))


def report_key(company, url, title=None):
    """(company, report kind, year) of a report link, or None: the same report published elsewhere."""
    # Upload folders (/2026/3/31/) date the upload, not the report: they must not set its year.
    path = re.sub(r"/20[12]\d/\d{1,2}(?:/\d{1,2})?(?=/)", "/", unquote(url or ""))
    text = _fold(" ".join(filter(None, [path, title])))
    kind = next((name for name, pattern in _KINDS if pattern.search(text)), None)
    years = [int(y) for y in re.findall(r"(?<!\d)(20[12]\d)(?!\d)", text)]
    return (company, kind, max(years)) if company and kind and years else None


def score_link(row, gap_companies=frozenset(), this_year=None, known_reports=frozenset()):
    """Fixed rules, so the same links always get the same order and no model call is needed."""
    this_year = this_year or datetime.now(timezone.utc).year
    url = row.get("url", "")
    text = _fold(" ".join(filter(None, [unquote(url), row.get("title")])))
    score = 0
    if urlsplit(url).path.lower().endswith(".pdf"):
        score += 3
    if _REPORT.search(text):
        score += 3
    if _FIGURES.search(text):
        score += 2
    company = row.get("company_id")
    if company in CORE_COMPANIES:
        score += 2
    if company in gap_companies:
        score += 2
    if row.get("period") or row.get("source_id"):
        score += 1                       # configured entry page: a known, primary source
    years = [int(y) for y in re.findall(r"(?<!\d)(20[12]\d)(?!\d)", text)]
    if years:
        newest = max(years)
        score += 2 if newest >= this_year - 1 else 1 if newest == this_year - 2 else -2
    if known_reports and report_key(company, url, row.get("title")) in known_reports:
        score -= 6                       # same company, report kind and year as a document already read
    return score


score_report = score_link               # reports keep the original rules


DEFAULT_TRUSTED_NEWS = ("cafef.vn", "vnexpress.net", "vietnambiz.vn", "thoibaonganhang.vn", "tuoitre.vn",
                        "thanhnien.vn", "vneconomy.vn", "baodautu.vn", "vietstock.vn", "tinnhanhchungkhoan.vn",
                        "nhandan.vn", "sbv.gov.vn", "vietnamnet.vn", "dantri.com.vn", "laodong.vn", "znews.vn")
DEFAULT_EVENT_TERMS = ("loi nhuan", "no xau", "giai ngan", "ra mat", "hop tac", "ky ket", "bo nhiem", "tong giam doc",
                       "tang von", "von dieu le", "trai phieu", "xep hang", "thanh tra", "xu phat", "sap nhap",
                       "thoai von", "chuyen nhuong", "mua lai", "thong tu", "quy dinh", "profit", "launch",
                       "partnership", "appoint", "merger", "acquisition", "rating", "bond", "fine")
# Events that matter more to a competitor brief than a partnership or an MOU: +2 on top of the event bonus.
DEFAULT_MAJOR_TERMS = ("thanh tra", "xu phat", "vi pham", "no xau", "loi nhuan", "ket qua kinh doanh", "xep hang",
                       "sap nhap", "mua lai", "thoai von", "rut giay phep", "chuyen doi mo hinh", "fine", "rating")


def news_options(ctx):
    """Scoring settings for news links (settings.collector), with defaults."""
    collector = ctx.settings.get("collector", {})
    interval = max(1, int(collector.get("run_interval_days", 3)))
    monitored = {_host(item["url"] if isinstance(item, dict) else item) for item in collector.get("monitor_pages", [])}
    return {"lookback": max(1, int(collector.get("news_lookback_days", 2 * interval))),
            "trusted": frozenset(monitored | {_host("https://" + h) for h in
                                              collector.get("trusted_news_hosts", DEFAULT_TRUSTED_NEWS)}),
            "events": tuple(_fold(term) for term in collector.get("news_event_terms", DEFAULT_EVENT_TERMS)),
            "major": tuple(_fold(term) for term in collector.get("news_major_event_terms", DEFAULT_MAJOR_TERMS)),
            "undated_penalty": int(collector.get("undated_penalty", -2))}


def score_news(row, today, *, lookback=6, trusted=frozenset(), events=DEFAULT_EVENT_TERMS, undated_penalty=-2,
               major=DEFAULT_MAJOR_TERMS,
               named=False):
    """Fixed rules for a news link: recent, from a known newsroom, naming the company, about an event.

    named: the title names a tracked company (found by the caller from entities.yaml).
    """
    text = _fold(" ".join(filter(None, [unquote(row.get("url", "")), row.get("title")])))
    age = published.age_days(row, today)
    score = undated_penalty if age is None else 4 if age <= 1 else 3 if age <= 3 else 2 if age <= lookback else -5
    host = _host(row.get("url", ""))
    if any(host == domain or host.endswith("." + domain) for domain in trusted):
        score += 2
    elif _mirror_of(row.get("url", ""), trusted):
        return -10                                    # a copy of a newsroom's article on another host
    if named:
        score += 2
    words = re.sub(r"[-_/.+]+", " ", text)          # URL slugs write words with hyphens
    if any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", words) for term in events):
        score += 2
    if any(re.search(rf"(?<!\w){re.escape(term)}(?!\w)", words) for term in major):
        score += 2
    if _FIGURES.search(text):
        score += 1
    if row.get("company_id") in CORE_COMPANIES:
        score += 1
    return score


def _mirror_of(url, trusted):
    """True when an untrusted host serves a trusted newsroom's path, e.g. vimob.sbs/vn-vi/vnexpress/..."""
    path = urlsplit(url).path.lower()
    return any(f"/{domain.split('.')[0]}/" in path for domain in trusted if len(domain.split('.')[0]) >= 5)


def _ranked(scored):
    """Highest score first, then the newest; another language copy of a kept link is dropped."""
    # Stable sorts, least important key first: equal scores used to fall back to URL order, which
    # put lhu.edu.vn ahead of a newer State Bank inspection story.
    scored = sorted(scored, key=lambda item: ("/en" not in item[1]["url"].lower(), item[1]["url"]))
    scored = sorted(scored, key=lambda item: str(item[1].get("published_at") or ""), reverse=True)
    scored = sorted(scored, key=lambda item: -item[0])
    kept, variants = [], set()
    for score, row in scored:
        key = _variant_key(row["url"])
        if key in variants:
            continue                     # another language copy of a link already kept
        variants.add(key)
        kept.append(row | {"score": score})
    return kept


def rank_links(rows, gaps=(), this_year=None, known_reports=frozenset()):
    gap_companies = frozenset(row.get("company_id") for row in gaps if row.get("company_id"))
    return _ranked((score_link(row, gap_companies, this_year, known_reports), row) for row in rows)


def rank_streams(rows, gaps=(), today=None, known_reports=frozenset(), options=None, named=frozenset()):
    """{"news", "report", "gap"}: ranked rows per stream. Gap rows (reports of a company with a coverage
    gap) also stay in the report stream, so an unused gap slot still lets them compete there.

    named: URLs whose title names a tracked company. Undated news get date_unknown=True.
    """
    today = today or datetime.now(timezone(timedelta(hours=7))).date()
    options = options or {}
    gap_companies = frozenset(row.get("company_id") for row in gaps if row.get("company_id"))
    news = [row for row in rows if row.get("search_kind") == "news"]
    reports = [row for row in rows if row.get("search_kind") != "news"]
    for row in news:
        if not row.get("published_at"):
            row["date_unknown"] = True
    ranked_reports = _ranked((score_report(row, gap_companies, today.year, known_reports), row) for row in reports)
    ranked_news, titles = [], set()
    for row in _ranked((score_news(row, today, named=row["url"] in named, **options), row) for row in news):
        title = _fold(row.get("title"))
        if title and title in titles:
            continue                     # the same article on another site: keep the best-scored copy
        titles.add(title)
        ranked_news.append(row)
    return {"news": ranked_news,
            "report": ranked_reports,
            "gap": [row for row in ranked_reports if row.get("company_id") in gap_companies]}


def _cached_search(ctx, query):
    hours = float(ctx.settings.get("collector", {}).get("search_cache_hours", 6))
    if hours <= 0:
        return None
    row = ctx.store.get_record("web_search_cache", sha256(query.encode("utf-8")).hexdigest())
    if not row or not isinstance(row.get("results"), list):
        return None
    since = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
    return row["results"] if row.get("searched_at", "") >= since else None


def _web_search_error(exc):
    if isinstance(exc, WebSearchError):
        return str(exc)
    if isinstance(exc, HTTPError):
        return f"Gateway HTTP {exc.code}"
    if isinstance(exc, URLError):
        reason = exc.reason
        number = getattr(reason, "errno", None)
        suffix = f" {number}" if number is not None else ""
        return f"Gateway connection failed ({type(reason).__name__}{suffix})"
    if isinstance(exc, TimeoutError):
        return "Gateway Web Search timed out"
    return f"Web Search failed ({type(exc).__name__})"


def _marked_copy(ctx, url):
    row = ctx.store.get_record("source_history", normalise_url(url)) or {}
    return bool((row.get("metadata") or {}).get("likely_duplicate"))


def search(ctx, watchlist: dict, gaps: list, limit: int) -> dict:
    links, pages = web_discovery.discover(ctx)
    from mi.collector.monitored_pages import discover as discover_monitored
    monitored, checks = discover_monitored(ctx)
    for source, results in (("publisher", links), ("monitor", monitored)):
        for url in dict.fromkeys(row["url"] for row in results):
            print(f"  collection  FOUND    source={source} {url}", flush=True)
    links.extend(monitored)
    pages.extend(checks)
    if ctx.settings.get("collector", {}).get("web_search", False):
        targets = query_plan(ctx, watchlist)
        # The store's SQLite connection belongs to this thread, so read the cache before the pool starts.
        cache = {target["query"]: _cached_search(ctx, target["query"]) for target in targets}

        def find(target):
            cached = cache.get(target["query"])
            if cached is not None:
                return cached, target | {"url": "web_search:" + target["company_id"], "cached": True,
                                         "outcome": "read" if cached else "no_results", "links_found": len(cached)}
            try:
                found = ctx.llm.search_web(target["query"], target.get("instruction"))
                valid = []
                for row in found:
                    try:
                        url = normalise_url(row["url"])
                    except (ValueError, KeyError, TypeError):
                        continue
                    if url.startswith("https://"):
                        valid.append(row | {"url": url, "company_id": target["company_id"],
                                            "report_type": "company_disclosure",
                                            "search_kind": target.get("kind", "report")})
                return valid, target | {
                    "url": "web_search:" + target["company_id"],
                    "outcome": "read" if valid else "no_results", "links_found": len(valid)}
            except Exception as exc:
                return [], target | {"url": "web_search:" + target["company_id"],
                                     "outcome": "error", "error": type(exc).__name__,
                                     "error_detail": _web_search_error(exc)}

        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, (found, page) in enumerate(pool.map(find, targets)):
                searched_at = datetime.now(timezone.utc).isoformat()
                ctx.store.put_record("web_search_queries", f"{ctx.run_id}:{index}",
                                     {key: value for key, value in page.items() if key != "instruction"}
                                     | {"run_id": ctx.run_id, "searched_at": searched_at})
                if page["outcome"] != "error" and not page.get("cached"):
                    ctx.store.put_record("web_search_cache", sha256(page["query"].encode("utf-8")).hexdigest(),
                                         {"query": page["query"], "searched_at": searched_at, "results": found})
                for row in found:
                    ctx.store.put_record("web_search_sources", row["url"], {
                        "url": row["url"], "title": row["title"], "run_id": ctx.run_id,
                        "query": page["query"], "searched_at": searched_at,
                        "provenance": "gateway_web_search_citation"})
                links.extend(found)
                pages.append(page)
                if page["outcome"] == "error":
                    print(f"  collection  ERROR    query={index + 1}/{len(targets)} "
                          f"company={page['company_id']} reason={page['error_detail']}", flush=True)
                print(f"  collection  LINKS    searched={index + 1} queries={len(targets)} "
                      f"links={len(found)} errors={int(page['outcome'] == 'error')} "
                      f"cached={int(bool(page.get('cached')))}", flush=True)
                for url in dict.fromkeys(row["url"] for row in found):
                    print(f"  collection  FOUND    query={index + 1}/{len(targets)} {url}", flush=True)
        links = list({row["url"]: row for row in links}.values())
    now = datetime.now(timezone.utc)
    live, expired = history.backlog_live(ctx, now)
    history.backlog_drop(ctx, expired, "expired")
    for url in expired:
        ctx.log.record("collector", url, "skipped", "backlog_expired")
    # Backlog first, so this run's data for the same URL wins.
    links = list({row["url"]: row for row in [dict(row) for row in live] + links}.values())
    published.fill(ctx, links)
    options = news_options(ctx)
    today = now.astimezone(timezone(timedelta(hours=7))).date()
    cutoff = today - timedelta(days=options["lookback"])
    stale = []
    for item in links:
        old = item.get("search_kind") == "news" and published.is_stale(item, cutoff)
        if old:
            stale.append(item["url"])
            if not (ctx.store.get_record("source_history", normalise_url(item["url"])) or {}).get("stale"):
                ctx.log.record("collector", item["url"], "skipped", "stale", published_at=item.get("published_at"),
                               lookback_days=options["lookback"])
                print(f"  collection  STALE    published={item.get('published_at')} {item['url']}", flush=True)
        history.observe(ctx, item, stale=old)
    known = {doc.url for doc in ctx.store.all_documents() if doc.file_version_id}
    history.backlog_drop(ctx, stale, "stale")
    history.backlog_drop(ctx, [row["url"] for row in live if row["url"] in known], "read")
    stats = {
        "observed": len(links),
        "known": sum(row["url"] in known for row in links),
        "pages_failed": sum(page["outcome"] == "error" for page in pages),
        "stale": len(stale), "backlog_expired": len(expired),
    }
    read = [ctx.store.get_record("source_history", url) or {} for url in known]
    known_reports = frozenset(filter(None, (report_key((row.get("metadata") or {}).get("company_id"), row.get("url"),
                                                       (row.get("metadata") or {}).get("title")) for row in read)))
    candidates = [row for row in links if row["url"] not in known and not row.get("likely_duplicate")
                  and history.eligible(ctx, row)]
    # The same article syndicated on another site (same title) is a copy of a news item already read.
    read_titles = {_fold((row.get("metadata") or {}).get("title")) for row in read} - {""}
    syndicated = [row for row in candidates if row.get("search_kind") == "news" and _fold(row.get("title")) in read_titles]
    for row in syndicated:
        history.observe(ctx, row | {"likely_duplicate": True})
        print(f"  collection  DEDUP    same_title=1 {row['url']}", flush=True)
    candidates = [row for row in candidates if row not in syndicated]
    # Sources marked paid or restricted in sources.yaml are refused at download; do not spend a slot on them.
    blocked = [row for row in candidates if history.restricted(ctx, row["url"])]
    for row in blocked:
        print(f"  collection  SKIP     restricted_source=1 {row['url']}", flush=True)
    candidates = [row for row in candidates if row not in blocked]
    stats["eligible"] = len(candidates)
    if not candidates:
        stats["backlog"] = len(live)
        return {"links": [], "pages": pages, "stats": stats}
    from mi.reference.entities import find_mentions
    entities = ctx.reference.entities
    named = frozenset(row["url"] for row in candidates if row.get("search_kind") == "news" and row.get("title")
                      and (find_mentions(row["title"], entities) if row.get("company_id") in (None, "other")
                           else row.get("company_id") in find_mentions(row["title"], entities)))
    streams = rank_streams(candidates, gaps, today, known_reports, options, named)
    for kind in ("news", "report"):
        for row in streams[kind][:5]:
            print(f"  collection  SCORE    kind={kind} score={row['score']} company={row.get('company_id') or '-'} "
                  f"date={row.get('published_at') or 'unknown'} {row['url']}", flush=True)
    quota = slot_quota(ctx.settings.get("collector", {}).get("slots"), limit)
    chosen = pick_slots(ctx, {kind: _spread_by_company(rows) for kind, rows in streams.items()}, quota, limit)
    picked = [row for kind in ("news", "gap", "report") for row in chosen.get(kind, [])]
    picked_urls = {row["url"] for row in picked}
    history.backlog_drop(ctx, picked_urls, "picked")
    waiting = [row for row in streams["news"] + streams["report"]
               if row["url"] not in picked_urls and not _marked_copy(ctx, row["url"])]
    history.backlog_keep(ctx, waiting, now)
    stats.update({f"{kind}_picked": len(chosen.get(kind, [])) for kind in ("news", "report", "gap")},
                 backlog=len(waiting))
    print("  collection  SLOTS    " + " ".join(f"{kind}={len(chosen.get(kind, []))}/{quota.get(kind, 0)}"
                                                for kind in ("news", "report", "gap"))
          + f" backlog={len(waiting)} stale={len(stale)} expired={len(expired)}", flush=True)
    links = [{key: value for key, value in row.items() if key != "score"} for row in picked]
    return {"links": links, "pages": pages, "stats": stats}
