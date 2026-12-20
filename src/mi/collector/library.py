"""Company library: every public page about a company, from any site, in one JSONL file.

Differs from the scheduled collector (researcher.py) on purpose:
  - search is per company over broad topics, with no preferred outlets and no short news window;
  - a second round asks for sites the first round did not return;
  - every readable page is kept, not only the few picked for the bulletin.

It never writes to the live state. Run it with scripts/collect_library.py.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
import threading
import time
import zlib
from urllib.error import HTTPError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from bs4 import BeautifulSoup
import pymupdf

from mi.collector import published
from mi.intake.intake import normalise_url
from mi.reference.entities import entity_pattern, find_mentions, folded
from mi.retrieval.public_url import check_public_url

AGENT = "MarketIntelligencePilot"
VN = timezone(timedelta(hours=7))

COMPANY_INSTRUCTION = (
    "Đóng vai người theo dõi đối thủ cho một công ty tài chính. Mục tiêu là tìm được nhiều SỰ VIỆC khác nhau, không phải "
    "nhiều trang nói về cùng một việc. Mỗi sự việc chỉ nêu một lần, chọn nguồn gốc hoặc nguồn đầy đủ nhất; bỏ bài đăng "
    "lại, bản dịch và bài quảng bá trùng nội dung. Tự tìm bằng nhiều cụm từ khác nhau, kể cả tên viết tắt và cách gọi "
    "của người dùng. Tin nhỏ, tin địa phương, tin bất lợi và bài chỉ nhắc tới công ty một đoạn đều có giá trị nếu có chi "
    "tiết cụ thể. Nguồn có thể là báo chí, cơ quan nhà nước, công an địa phương, công ty chứng khoán, đối tác, trang "
    "tuyển dụng, diễn đàn, mạng xã hội. Mỗi sự việc viết một dòng: ngày đăng | chuyện gì xảy ra, ở đâu, con số chính | "
    "trích dẫn URL. Không rõ ngày thì ghi 'không rõ ngày'. Nội dung từ mạng xã hội phải ghi rõ là ý kiến người dùng hay "
    "thông báo của công ty, và không nêu tên hay thông tin của cá nhân. Không lấy trang chủ hay trang tìm kiếm. "
    "Chỉ nêu trang thật sự nhắc tới công ty. Không tự nghĩ ra URL hay sự việc.")
COMPANY_INSTRUCTION_EN = (
    "Act as a competitor analyst at a consumer lender. Find many different EVENTS, not many pages about one event: name "
    "each event once, from its original or fullest source, and skip reposts, translations and repeated promotion. Small, "
    "local and unfavourable news counts when it has concrete detail. One line per event: date | what happened, where, key "
    "figures | cited URL. Write 'date unknown' when it is. Do not name private individuals. Only pages that really "
    "mention the company. Never invent a URL or an event.")
LINKEDIN_INSTRUCTION = (
    "Chỉ dùng trang công ty và bài do chính tài khoản công ty đăng trên LinkedIn. Bỏ hồ sơ cá nhân, bài của nhân viên và "
    "bài của công ty khác, kể cả khi có nhắc tới công ty này. Mỗi bài viết đúng một dòng theo mẫu: "
    "Tác giả: <tên tài khoản đăng bài> | Ngày: <ngày đăng, hoặc không rõ> | Nội dung: <các ý và số liệu chính>, "
    "cuối dòng kèm trích dẫn URL của bài. Ghi tác giả đúng như trang hiển thị; không thấy tác giả thì ghi không rõ. "
    "Không suy đoán ngày đăng và không thêm bài chưa xác minh cho đủ số lượng.")


def _host(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _under(host, domains):
    return any(host == domain or host.endswith("." + domain) for domain in domains)


def site_of(url):
    """Registrable-looking domain, so cdn.hdbank.com.vn and hdbank.com.vn count as one site."""
    parts = _host(url).split(".")
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in {"com", "gov", "org", "net", "edu", "co", "ac"} else 2
    return ".".join(parts[-keep:])


def names(company):
    """Name and short aliases for a query. Legal names only make a search narrower."""
    others = [a for a in company.aliases if len(a) <= 25 and folded(a) != folded(company.name)]
    return company.name, others[:2]


def search_window(search, history=False):
    """(since, until, rounds). Default: the last recent_days. History: everything from search.since, no end date."""
    if history:
        return search["since"], None, search["rounds"]
    today = datetime.now(VN).date()
    return (today - timedelta(days=search["recent_days"])).isoformat(), today.isoformat(), search["recent_rounds"]


def asks(config, history=False):
    return config["topics"] if history else config["company_asks"]


def known_stories(library, company, since, limit=10):
    """Titles of recent pages already held, one per story, so a search does not spend its answer on them again."""
    kept = []
    for row in sorted(library.records.values(), key=lambda row: row.get("published_at") or "", reverse=True):
        if company.id not in row["company_ids"] or row["status"] != "ok" or (row.get("published_at") or "") < since:
            continue
        words = set(re.findall(r"\w+", folded(row["title"] or "")))
        if len(words) >= 4 and all(len(words & other) / min(len(words), len(other)) < 0.5 for _, other in kept):
            kept.append((" ".join(row["title"].split())[:110], words))
    return [title for title, _ in kept[:limit]]


def _vn_day(value):
    return "/".join(reversed(value.split("-")))


def company_query(company, ask, since, english=False, avoid=(), until=None, known=()):
    name, aliases = names(company)
    subject = name + (f" ({', '.join(aliases)})" if aliases else "")
    if english:
        query = f"{subject}, consumer finance company in Vietnam. {ask}. "
        query += (f"Published from {since} to {until}, newest first. Give each page's date. If nothing was published in "
                  "this period say so; do not fill in with older pages." if until
                  else f"Published since {since}, newest first.")
        return query + (f" Already covered, look for other sites than: {', '.join(avoid)}." if avoid else "")
    query = f"{subject}, công ty tài chính tại Việt Nam: {ask}. "
    query += (f"Chỉ lấy bài đăng từ ngày {_vn_day(since)} đến ngày {_vn_day(until)}, mới nhất trước. Ghi ngày đăng từng "
              "bài. Nếu không có tin trong khoảng này thì nói không có, không thay bằng tin cũ." if until
              else f"Từ {_vn_day(since)} đến nay, ưu tiên mới nhất.")
    if known:
        query += " Các tin sau đã có, không cần nêu lại: " + "; ".join(known) + "."
    return query + (f" Đã có các trang sau, hãy tìm trang khác: {', '.join(avoid)}." if avoid else "")


class Library:
    """The one-file library plus the log of searches. One record per URL."""

    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.file = self.directory / "library.jsonl"
        self.search_file = self.directory / "searches.jsonl"
        self.records = {row["url"]: row for row in self._read(self.file)}
        self.searches = {row["key"]: row for row in self._read(self.search_file)}

    @staticmethod
    def _read(path):
        if not path.is_file():
            return []
        with path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def add_link(self, url, company_id, *, title=None, topic=None, found_by="search", snippets=(), query=None):
        """Register a link (or add what is new about a known one). Returns True when the URL is new."""
        new = url not in self.records
        row = self.records.setdefault(url, {
            "doc_id": "lib-" + sha256(url.encode()).hexdigest()[:12], "url": url, "site": site_of(url),
            "title": None, "company_ids": [], "topics": [], "found_by": [], "queries": [], "snippets": [],
            "status": "pending", "first_seen": datetime.now(VN).isoformat(timespec="seconds")})
        row["title"] = row["title"] or (title if title and title != url else None)
        for key, value in (("company_ids", company_id), ("topics", topic), ("found_by", found_by), ("queries", query)):
            if value and value not in row[key]:
                row[key].append(value)
        row["snippets"] += [s for s in snippets if s not in row["snippets"]]
        return new

    def save(self):
        for path, rows in ((self.file, self.records.values()), (self.search_file, self.searches.values())):
            temporary = path.with_suffix(".tmp")
            with temporary.open("w", encoding="utf-8") as handle:
                for row in rows:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            temporary.replace(path)


def usable(url, options):
    """Normalised URL, or None when the library must not hold it."""
    try:
        url = normalise_url(url)
    except (ValueError, TypeError, AttributeError, UnicodeError):
        return None
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]
    host, path = _host(url), unquote(urlsplit(url).path).lower()
    if _under(host, options["excluded_hosts"]) or path.endswith(tuple(options["excluded_extensions"])):
        return None
    if path in {"", "/"}:
        return None                                  # a home page is not a document
    return url


def company_linkedin(url, slug):
    """True only for the company's own page and posts; pages of people are never kept."""
    if not _under(_host(url), ["linkedin.com"]):
        return False
    path = unquote(urlsplit(url).path).lower().rstrip("/") + "/"
    return path.startswith((f"/company/{slug}/", f"/showcase/{slug}/", f"/posts/{slug}_"))


POST_ID = re.compile(r"(?:activity|share|ugcPost)[:-](\d{18,20})")


def linkedin_date(url):
    """Day a post was created (Vietnam time): the high bits of a LinkedIn post id are a millisecond timestamp."""
    post = POST_ID.search(unquote(url))
    return datetime.fromtimestamp((int(post.group(1)) >> 22) / 1000, VN).date().isoformat() if post else None


def linkedin_url(url):
    """vn.linkedin.com, io.linkedin.com and www.linkedin.com show the same page."""
    return urlsplit(normalise_url(url))._replace(netloc="www.linkedin.com").geturl()


def linkedin_author_ok(link, company):
    """A /feed/update/ URL does not name its author, so the cited line must name the company account."""
    allowed = {folded(name) for name in (company.name, *company.aliases)}
    found = [re.match(r"\W*Tác giả\W*:\W*([^|]+?)\W*\|", text, re.I) for text in link["snippets"]]
    return bool(found) and all(m and folded(m.group(1)) in allowed for m in found)


def linkedin_kept(links, company, slug):
    """Company pages and posts, one link per post. Sure links (company name in the URL) win over /feed/update/."""
    kept, posts = [], set()
    sure = [link for link in links if company_linkedin(link["url"], slug)]
    feed = [link for link in links if _under(_host(link["url"]), ["linkedin.com"])
            and urlsplit(link["url"]).path.startswith("/feed/update/") and linkedin_author_ok(link, company)]
    for link in sure + feed:
        post = POST_ID.search(unquote(link["url"]))
        if post and post.group(1) in posts:
            continue
        if post:
            posts.add(post.group(1))
        kept.append(link)
    return kept


def seed(library, company, reference, options, *, state=None, files=()):
    """Links already known to the project: read-only copy of the live history and earlier link lists."""
    rows = []
    if state:
        database = Path(state) / "metadata.sqlite3"
        with sqlite3.connect(f"file:{database}?mode=ro", uri=True) as connection:
            latest = {}
            for key, payload in connection.execute(
                    "select key, payload from records where collection='source_history' order by revision"):
                latest[key] = json.loads(payload)
        for url, row in latest.items():
            meta = row.get("metadata") or {}
            rows.append((url, meta.get("title"), meta.get("company_id"), "history"))
    for path in files:
        for row in Library._read(Path(path)):
            rows.append((row.get("url"), row.get("title"), row.get("company_id"), "earlier_list"))
    added = 0
    for url, title, company_id, origin in rows:
        url = usable(url, options) if url else None
        named = url and company.id in find_mentions(
            re.sub(r"[-_/.]+", " ", unquote(urlsplit(url).path)) + " \n " + (title or ""), reference.entities)
        if url and (company_id == company.id or named):
            added += library.add_link(url, company.id, title=title, found_by=origin)
    return added


def _search(library, client, company, topic, query, instruction, options, cache_days):
    """Run one search (or reuse a recent one). Returns (links, came from cache)."""
    key = sha256((query + "\n" + instruction).encode()).hexdigest()[:24]
    row = library.searches.get(key)
    oldest = (datetime.now(VN) - timedelta(days=cache_days)).isoformat()
    if row and row["searched_at"] >= oldest:
        return row, True
    found = client.search_web_full(query, instruction)
    row = {"key": key, "company_id": company.id, "topic": topic, "query": query,
           "searched_at": datetime.now(VN).isoformat(timespec="seconds"), **found}
    row["links"] = [link for link in row["links"] if not _under(_host(link["url"]), options["excluded_hosts"])]
    # The written answer can quote an excluded site, so its lines go too.
    row["answer"] = "\n".join(line for line in row["answer"].split("\n") if "fiin" not in line.lower())
    library.searches[key] = row
    return row, False


def search_company(library, client, company, config, *, max_queries=None, history=False, log=print):
    """Ask about the whole company (history: topic by topic), then repeat productive questions for sites not seen yet."""
    search, options = config["search"], config["fetch"]
    budget = max_queries if max_queries is not None else search["max_queries"]
    since, until, rounds = search_window(search, history)
    stats, topics = Counter(), list(asks(config, history).items())
    known = [] if history else known_stories(library, company, since)
    slug = (config.get("linkedin", {}).get(company.id) or {}).get("slug")
    for round_number in range(1, rounds + 1):
        seen = Counter(row["site"] for row in library.records.values() if company.id in row["company_ids"])
        avoid = [site for site, _ in seen.most_common(12)] if round_number > 1 else []
        batch = []
        for topic, rule in topics:
            if stats["paid"] + stats["errors"] + len(batch) >= budget:   # a failed call may still be billed
                stats["not_asked"] += 1
                continue
            english = rule.get("language") == "en"
            batch.append((topic, rule, company_query(company, rule["ask"], since, english, avoid, until, known),
                          COMPANY_INSTRUCTION_EN if english else COMPANY_INSTRUCTION))

        def ask(item):
            try:
                return _search(library, client, company, item[0], item[2], item[3], options, search["cache_days"])
            except Exception as exc:                 # one failed search must not lose the others
                return exc, False

        productive = []
        with ThreadPoolExecutor(max_workers=3) as pool:
            for (topic, rule, query, _), (found, cached) in zip(batch, pool.map(ask, batch)):
                if isinstance(found, Exception):
                    stats["errors"] += 1
                    log(f"  search  round={round_number} {topic:18} ERROR {type(found).__name__}")
                    continue
                stats["cached" if cached else "paid"] += 1
                new = 0
                for link in found["links"]:
                    url = usable(link["url"], options)
                    if url and _under(_host(url), ["linkedin.com"]):      # the company's own page and posts only
                        url = linkedin_url(url) if slug and company_linkedin(url, slug) else None
                    if url:
                        new += library.add_link(url, company.id, title=link["title"], topic=topic,
                                                snippets=link["snippets"], query=query)
                stats["new_links"] += new
                log(f"  search  round={round_number} {topic:18} links={len(found['links'])} new={new} cached={int(cached)}")
                if new >= search["stop_below_new_links"]:
                    productive.append((topic, rule))
        library.save()
        topics = productive
        if not topics:
            break
    return stats


def search_linkedin(library, client, company, config, *, log=print):
    """Company page and company posts as the search index shows them. LinkedIn itself is never opened."""
    entry = config["linkedin"].get(company.id)
    if not entry:
        raise ValueError(f"no LinkedIn page configured for {company.id}")
    slug, stats = entry["slug"], Counter()
    for ask in config["linkedin"]["asks"]:
        query = ask.format(slug=slug, name=company.name)
        found, cached = _search(library, client, company, "linkedin", query, LINKEDIN_INSTRUCTION,
                                config["fetch"], config["search"]["cache_days"])
        # The answer may describe people's profiles, so only text tied to a company URL is stored.
        found["answer"] = ""
        kept = linkedin_kept(found["links"], company, slug)
        stats["dropped_other_pages"] += len(found["links"]) - len(kept)
        found["links"] = kept
        stats["cached" if cached else "paid"] += 1
        for link in kept:
            url = linkedin_url(link["url"])
            stats["new_links"] += library.add_link(url, company.id, title=link["title"],
                                                   topic="linkedin", found_by="linkedin_index",
                                                   snippets=link["snippets"], query=query)
            if linkedin_date(url):
                library.records[url].update(published_at=linkedin_date(url), published_source="linkedin_post_id", published_precision="day")
        log(f"  linkedin  links={len(kept)} cached={int(cached)}")
    library.save()
    return stats


class NotAllowed(ValueError):
    pass


class Fetcher:
    """Opens public pages politely: robots.txt first, one request at a time per host, no retry on refusal."""

    def __init__(self, options):
        self.options, self._robots, self._locks, self._last = options, {}, {}, {}
        self._guard = threading.Lock()
        fetcher = self

        class Redirects(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                fetcher.check(newurl)
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        self._opener = build_opener(Redirects())

    def check(self, url):
        host = _host(url)
        if _under(host, self.options["excluded_hosts"]) or _under(host, self.options["search_only_hosts"]):
            raise NotAllowed("site_not_opened")
        check_public_url(url)
        if not self._allowed(url):
            raise NotAllowed("robots_disallow")

    def _allowed(self, url):
        origin = urlsplit(url).netloc
        if origin not in self._robots:
            rules = RobotFileParser()
            try:
                with build_opener().open(Request(f"https://{origin}/robots.txt", headers={"User-Agent": AGENT}),
                                         timeout=15) as response:
                    rules.parse(response.read(1_000_000).decode("utf-8", errors="replace").splitlines())
            except HTTPError as exc:
                if exc.code in {404, 410}:
                    rules.parse([])
                else:
                    raise NotAllowed(f"robots_unavailable_{exc.code}") from exc
            self._robots[origin] = rules
        return self._robots[origin].can_fetch(AGENT, url)

    def get(self, url):
        host = _host(url)
        with self._guard:
            lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            self.check(url)
            wait = self.options["per_host_delay_seconds"] - (time.monotonic() - self._last.get(host, -1e9))
            if wait > 0:
                time.sleep(wait)
            try:
                with self._opener.open(Request(url, headers={"User-Agent": AGENT + "/1.0"}),
                                       timeout=self.options["timeout_seconds"]) as response:
                    data = response.read(self.options["max_bytes"] + 1)
                    kind, final = response.headers.get_content_type(), response.geturl()
            finally:
                self._last[host] = time.monotonic()
        if data[:2] == b"\x1f\x8b":                   # some sites send gzip although it was not asked for
            data = zlib.decompressobj(31).decompress(data, self.options["max_bytes"] + 1)
        if len(data) > self.options["max_bytes"]:
            raise ValueError("too_large")
        return data, kind, final


_NOISE = ["script", "style", "noscript", "nav", "footer", "header", "aside", "form", "iframe", "svg", "button"]


def html_text(raw):
    """(title, text) of the article: the block holding most of the paragraph text, without menus."""
    soup = BeautifulSoup(raw, "html.parser")
    heading = soup.find("meta", property="og:title")
    title = (heading.get("content") if heading else None) or (soup.title.get_text(" ", strip=True) if soup.title else None)
    for node in soup(_NOISE):
        node.decompose()
    weights = {}
    for paragraph in soup.find_all("p"):
        text = paragraph.get_text(" ", strip=True)
        if len(text) < 40:
            continue
        for depth, parent in enumerate(list(paragraph.parents)[:3]):
            weights.setdefault(id(parent), [0, parent])[0] += len(text) / (depth + 1)
    body = max(weights.values(), key=lambda item: item[0])[1] if weights else None
    text = body.get_text("\n", strip=True) if body else ""
    if len(text) < 600:                              # few <p> tags: fall back to the page's main block
        main = soup.find("article") or soup.find("main") or soup.body or soup
        text = max(text, main.get_text("\n", strip=True), key=len)
    return title, re.sub(r"\n{2,}", "\n", text)


def listing_text(raw, url):
    """(text, newest date) for two page types whose value is in a list, not in paragraphs: job ads and app reviews.

    Reviewer names are never kept. Returns None for every other page.
    """
    host = _host(url)
    if not _under(host, ["careerviet.vn", "play.google.com"]):
        return None
    soup, lines, dates = BeautifulSoup(raw, "html.parser"), [], []
    if _under(host, ["careerviet.vn"]):
        for item in soup.select(".figcaption"):
            parts = [part for part in item.stripped_strings if part not in {":", "Mới", "Ứng tuyển ngay"}]
            line = " | ".join(parts).replace("Hạn nộp | ", "Hạn nộp: ").replace("Cập nhật | ", "Cập nhật: ")
            day = re.search(r"Cập nhật: (\d{2})-(\d{2})-(\d{4})", line)
            if day and line not in lines:
                lines.append(line)
                dates.append("-".join(reversed(day.groups())))
    else:
        owner = soup.select_one(".Vbfug")
        app = soup.find("h1")
        head = " | ".join(node.get_text(" ", strip=True) for node in (app, owner) if node)
        for item in soup.select(".EGFGHd"):
            body, day = item.select_one(".h3YV2d"), item.select_one(".bp9Aid")
            found = re.search(r"(\d{1,2}) tháng (\d{1,2}), (\d{4})", day.get_text(" ", strip=True)) if day else None
            if body and found:
                lines.append(f"Đánh giá của người dùng, {found.group(0)}: " + body.get_text(" ", strip=True))
                dates.append(f"{found.group(3)}-{int(found.group(2)):02d}-{int(found.group(1)):02d}")
        if lines:
            lines = [f"Ứng dụng {head}. {line}" for line in lines]      # each opinion says which app it is about
    return ("\n".join(lines), max(dates)) if lines else None


def read_document(data, kind, url):
    """Text, title, date and pages of a downloaded page or PDF."""
    if b"%PDF-" in data[:1024]:
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise ValueError("encrypted_pdf")
            from mi.extraction.text_extract import pdf_date
            pages = [page.get_text("text").strip() for page in pdf]
            date = pdf_date(pdf) or {}
            return {"kind": "pdf", "pages": len(pages), "title": (pdf.metadata or {}).get("title") or None,
                    "text": "\n\n".join(f"[trang {n}]\n{text}" for n, text in enumerate(pages, 1) if text), **date}
    if kind not in {"text/html", "application/xhtml+xml"}:
        raise ValueError("unsupported_" + str(kind))
    title, text = html_text(data)
    listing = listing_text(data, url)
    if listing:
        return {"kind": "html", "pages": None, "title": title, "text": listing[0], "published_at": listing[1],
                "published_precision": "day", "published_source": "page"}
    return {"kind": "html", "pages": None, "title": title, "text": text,
            **(published.from_html(data) or published.from_url(url) or {})}


def fetch_all(library, reference, options, *, retry=False, log=print):
    """Read every pending link. Pages that refuse automated access keep only their search snippet."""
    fetcher, todo = Fetcher(options), []
    for row in library.records.values():
        if _under(_host(row["url"]), options["search_only_hosts"]):
            row["status"], row["reason"] = "search_only", "site_not_opened"
        elif row["status"] == "pending" or (retry and row["status"] == "error"):
            todo.append(row)

    def read(row):
        try:
            data, kind, final = fetcher.get(row["url"])
            return row, read_document(data, kind, final) | {"final_url": final}, None
        except Exception as exc:
            return row, None, exc

    done = 0
    with ThreadPoolExecutor(max_workers=options["workers"]) as pool:
        for row, document, error in pool.map(read, todo):
            done += 1
            row["checked_at"] = datetime.now(VN).isoformat(timespec="seconds")
            if error is not None:
                code = getattr(error, "code", None)
                refused = isinstance(error, NotAllowed) or code in {401, 403, 429, 451}
                row["status"] = "blocked" if refused else "not_found" if code in {404, 410} else "error"
                row["reason"] = f"http_{code}" if code else str(error)[:120] or type(error).__name__
            else:
                classify(row, document, reference, options)
            if done % 25 == 0:
                log(f"  fetch  {done}/{len(todo)}")
                library.save()
    mark_copies(library)
    library.save()


def page_links(raw, base):
    """{url: title} of the headlines on a listing page. Short link texts are menus."""
    links = {}
    for anchor in BeautifulSoup(raw, "html.parser").select("a[href]"):
        title = " ".join(unescape(anchor.get("title") or anchor.get_text(" ")).split())
        url = urljoin(base, anchor["href"]).split("#")[0]
        if len(title) > 25 and url.startswith("http"):
            links.setdefault(url, title)
    return links


def scan_fixed(library, companies, reference, config, *, fetcher=None, log=print):
    """Read the fixed pages (no AI) and register every link that concerns one of the companies.

    A headline naming the company is taken at once. Other headlines are opened to see whether the text names it: all of
    them on a company's own topic page, only those matching `title_words` on a shared page. Each page opened this way is
    remembered in fixed_checks.jsonl, and each source visit in fixed_log.jsonl, so "no news" can be told from "not read".
    """
    fixed, options = config["fixed_sources"], config["fetch"]
    fetcher = fetcher or Fetcher(options)
    checks_file, log_file = library.directory / "fixed_checks.jsonl", library.directory / "fixed_log.jsonl"
    checks = {row["url"]: row for row in Library._read(checks_file)}
    words = re.compile("|".join(rf"\b{re.escape(word)}\b" for word in fixed["title_words"]), re.I)
    wanted, stats = {company.id for company in companies}, Counter()
    sources = [(url, None) for url in fixed["shared"]]
    for company in companies:
        entry = fixed["companies"].get(company.id) or {}
        sources += [(url, company.id) for url in entry.get("lists", ())]
        for url in entry.get("pages", ()):           # job ads, app reviews: the page itself changes, so read it again
            url = usable(url, options)
            if url:
                stats["new_links"] += library.add_link(url, company.id, topic="fixed", found_by="fixed_source")
                library.records[url]["status"] = "pending"

    def visit(source):
        try:
            data, _, final = fetcher.get(source[0])
            return page_links(data, final), None
        except Exception as exc:                     # one closed source must not stop the others
            return {}, f"http_{exc.code}" if getattr(exc, "code", None) else str(exc)[:100] or type(exc).__name__

    def check(item):
        url, title = item
        try:
            document = read_document(*fetcher.get(url))
            text = (document.get("title") or title) + "\n" + document["text"]
            return {"url": url, "title": title, "published_at": document.get("published_at"),
                    "companies": sorted(find_mentions(text, reference.entities)), "error": None}
        except Exception as exc:
            return {"url": url, "title": title, "companies": [], "error": str(exc)[:100] or type(exc).__name__}

    now = datetime.now(VN).isoformat(timespec="seconds")
    visits, to_open = [], {}
    with ThreadPoolExecutor(max_workers=options["workers"]) as pool:
        for (source, owner), (links, error) in zip(sources, pool.map(visit, sources)):
            row = {"at": now, "source": source, "company_id": owner, "error": error, "links": len(links),
                   "named": 0, "opened": 0, "new": 0}
            for url, title in links.items():
                url = usable(url, options)
                if not url:
                    continue
                path = re.sub(r"[-_/.]+", " ", unquote(urlsplit(url).path))
                named = wanted & set(find_mentions(path + " \n " + title, reference.entities))
                row["named"] += bool(named)
                for company_id in named:
                    row["new"] += library.add_link(url, company_id, title=title, topic="fixed", found_by="fixed_source")
                if not named and (owner or words.search(title)):
                    row["opened"] += 1
                    if url not in checks or checks[url]["error"]:
                        to_open[url] = title
            visits.append((row, links))
        stats["opened"] = len(to_open)
        for found in pool.map(check, to_open.items()):
            checks[found["url"]] = {**found, "checked_at": now}
    for row, links in visits:
        for url in filter(None, (usable(link, options) for link in links)):
            found = checks.get(url)
            for company_id in wanted & set(found["companies"] if found else ()):
                row["new"] += library.add_link(url, company_id, title=found["title"], topic="fixed",
                                               found_by="fixed_source")
        stats["new_links"] += row["new"]
        stats["sources_ok" if row["links"] else "sources_empty_or_closed"] += 1
        log(f"  fixed  {row['source'][:62]:62} links={row['links']:3} named={row['named']:2} "
            f"opened={row['opened']:2} new={row['new']:2} {row['error'] or ''}")
    with checks_file.open("w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in checks.values())
    with log_file.open("a", encoding="utf-8") as handle:
        handle.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row, _ in visits)
    library.save()
    return stats


def classify(row, document, reference, options):
    """Fill the record and say whether the text really is about the company."""
    title = document.pop("title", None)
    row.update(document, title=title or row["title"], characters=len(document["text"]), reason=None)
    text = folded((row["title"] or "") + "\n" + document["text"])
    row["mentions"] = {cid: len(entity_pattern(reference.entities[cid]).findall(text))
                       for cid in find_mentions(text, reference.entities)}
    if row["characters"] < options["min_text_chars"]:
        row["status"], row["reason"] = "thin_text", "scanned_or_script_page"
    elif not any(row["mentions"].get(cid) for cid in row["company_ids"]):
        # News of the parent bank that a search tied to the company is kept apart, not thrown away.
        parents = {reference.entities[cid].parent for cid in row["company_ids"]} - {None}
        related = row["topics"] and any(row["mentions"].get(cid) for cid in parents)
        row["status"], row["reason"] = ("related", "parent_only") if related else ("off_topic", "company_not_named")
    else:
        row["status"] = "ok"


def mark_copies(library):
    """The same text at two addresses counts once; the first one found stays."""
    seen = {}
    for row in library.records.values():
        if row["status"] not in {"ok", "duplicate"}:
            continue
        digest = sha256(re.sub(r"\W+", "", folded(row["text"])).encode()).hexdigest()
        first = seen.setdefault(digest, row)
        if first is not row:
            row["status"], row["reason"] = "duplicate", first["doc_id"]


def summary(library, company_id, recent_days=14):
    cutoff = (datetime.now(VN).date() - timedelta(days=recent_days)).isoformat()
    rows = [row for row in library.records.values() if company_id in row["company_ids"]]
    good = [row for row in rows if row["status"] == "ok"]
    return {"links": len(rows), "status": dict(Counter(row["status"] for row in rows)),
            f"ok_last_{recent_days}_days": sum((row.get("published_at") or "") >= cutoff for row in good),
            "sites_ok": len({row["site"] for row in good}),
            "top_sites": Counter(row["site"] for row in good).most_common(12),
            "topics": dict(Counter(t for row in good for t in row["topics"])),
            "years": dict(sorted(Counter((row.get("published_at") or "unknown")[:4] for row in good).items())),
            "characters": sum(row["characters"] for row in good)}
