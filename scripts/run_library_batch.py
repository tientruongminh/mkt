"""Run the real pipeline on recent pages of the company library, in its own state, and build one HTML file.

  .venv/bin/python scripts/run_library_batch.py prepare --name fe-v2 --company fe --days 21   group by story, queue (1 AI call)
  .venv/bin/python scripts/run_library_batch.py run     --name fe-v2                          AI reading + HTML (paid)
  .venv/bin/python scripts/run_library_batch.py html    --name fe-v2                          rebuild the HTML only (free)

Everything stays in var/library/runs/<name>/. The live state, the live site and GitLab Pages are never touched, and the
wider reading prompt below is used here only: the scheduled run keeps mi.research_insights.INSTRUCTIONS as it is.

Steps added around the pipeline: pages about one story are grouped and only the fullest are read; the page text comes
from the library (the article block, without menus and side stories); cards of one story are merged into one article.
"""
import argparse
import base64
from datetime import datetime, timedelta, timezone
from html import escape
import json
import mimetypes
import os
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "scripts")]
LIBRARY = ROOT / "var" / "library"
VN = timezone(timedelta(hours=7))
LABELS = ["Kết quả kinh doanh", "Cổ đông và vốn", "Sản phẩm và ưu đãi", "Đối tác và kênh bán", "Nhân sự và tuyển dụng",
          "Gian lận và bảo mật", "Pháp lý", "Khách hàng phản ánh", "Công nghệ", "Cộng đồng và thương hiệu", "Khác"]

GROUP = """
You sort collected web pages about one company for a competitor newsletter. Group pages that report the same event or
campaign into one story, including reposts, translations and differently worded promotion of the same campaign.
For each story choose in "read" the 1 to 3 pages that together hold all the distinct facts: prefer Vietnamese originals
and full texts over translations and excerpts; add a second or third page only when it brings facts the first lacks.
Be strict about one story per subject: all pages on the same season's campaign are one story even when their titles or
angles differ; all pages giving results for the same financial period, quarterly or cumulative, are one story, including
broker bulletins that mention the company in one paragraph; all job ads are one story. Pages of unlike kinds are not
merged. Filings by the parent bank or a shareholder are stories of their own and are never dropped.
Put the story's other pages in "same". Put in "drop" pages with no event: how-to guides, category pages, general profiles.
App user reviews and lists of job ads are stories. Every page id appears exactly once.
Return {"stories": [{"name": "short Vietnamese name", "read": ["id"], "same": ["id"]}],
"drop": [{"id": "...", "reason": "short Vietnamese reason"}]}.
"""
READING_EXTRA = """
Additional rules for this batch, which override the above where they differ:
Write every headline, summary and indicator_label in Vietnamese, also when the evidence is in another language.
The scope is everything a competitor would want to know, not only growth and results: fraud and impersonation, staff or
agent misconduct, collection practices, court cases and penalties, customer complaints, app faults, data security, hiring
volume and which functions and places are hiring, leadership changes, layoffs, branches, shareholders and the parent
group, marketing campaigns, partners, social media activity. Concrete detail (amounts, dates, places, numbers) comes first;
leave out slogans and general statements of intent.
"VND 1.184 trillion" is written "1.184 tỷ đồng" in Vietnamese, never "1.184 nghìn tỷ đồng".
User reviews are opinions of single users: say so, never present them as confirmed faults, never name a person.
For a list of job ads write one or two cards on what the hiring shows (functions, places), not one card per job.
When the evidence is about the parent bank or a shareholder and does not name the lender, use the company given in
"subject_company", and state in the summary that the document does not mention that lender.
"""
MERGE = """
You edit a Vietnamese competitor newsletter. Each story has evidence-checked points. For each story write one headline and
a summary of one or two sentences, in plain Vietnamese news style, using only facts in its points: no advice, no opinion, no
new numbers, no reason that is not stated. Keep points that give other lenders' results for the same period as comparison. Keep the attribution of opinions and user reviews. In "points" keep at most 5 ids,
most informative first, and drop points that repeat another one or only state general intentions. Choose "label" from
"labels". Order the stories by how much a competitor's management should care, most important first.
Return {"stories": [{"story": "id", "headline": "...", "summary": "...", "label": "...", "points": ["id"]}]}.
"""


def client(base):
    from mi.core.config import load_settings
    from mi.core.llm import LLMClient
    settings = load_settings()
    settings["storage"] = {"backend": "local", "directory": str(base / "state")}     # token log of this batch
    return LLMClient(settings)


def window_rows(company, days):
    """Readable library pages of the company published in the last N days, job lists cut to its own recent ads."""
    from mi.collector import library as lib
    from mi.reference.entities import folded
    since = (datetime.now(VN).date() - timedelta(days=days)).isoformat()
    rows = []
    for line in (LIBRARY / "library.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        if (company.id not in row["company_ids"] or row["status"] not in {"ok", "related"}
                or (row.get("published_at") or "") < since):
            continue
        if lib.site_of(row["url"]) == "careerviet.vn" and "Cập nhật: " in row["text"]:
            ads = []
            for ad in row["text"].split("\n"):
                day = re.search(r"Cập nhật: (\d{2})-(\d{2})-(\d{4})", ad)
                if day and folded(company.name) in folded(ad) and "-".join(reversed(day.groups())) >= since:
                    ads.append(ad[:day.end()])
            if not ads:
                continue
            row["text"] = "\n".join(ads)
        rows.append(row)
    return rows


def clean_page(row, company):
    """The article text as a plain page. Short lines are joined so a list stays together as one passage."""
    lines = [line.strip() for line in row["text"].split("\n") if line.strip()]
    paragraphs, short = [], []
    for line in lines:
        if len(line) >= 160 and "Cập nhật: " not in line:
            if short:
                paragraphs.append(" ; ".join(short))
                short = []
            paragraphs.append(line)
        else:
            short.append(line)
            if sum(map(len, short)) > 1800:
                paragraphs.append(" ; ".join(short))
                short = []
    if short:
        paragraphs.append(" ; ".join(short))
    title = escape(row["title"] or row["url"])
    # The heading decides whose figures unnamed passages are. A page about several lenders must not get this company's
    # name there: on 17/12/2026 industry totals were booked as FE CREDIT figures that way.
    several = len(row.get("mentions") or {}) > 2
    heading = title if several or company.name.lower() in title.lower() else f"{title} ({escape(company.name)})"
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{title}</title></head><body><article><h1>{heading}</h1>'
            + "".join(f"<p>{escape(text)}</p>" for text in paragraphs) + "</article></body></html>")


def prepare(base, company_id, days):
    from mi.collector import history, library as lib
    from mi.core.config import load_yaml
    from mi.intake import intake
    from mi.pipeline import build_context

    state, originals = base / "state", base / "downloads"
    if state.exists():
        sys.exit(f"{state} already exists; choose another --name")
    originals.mkdir(parents=True)
    ctx = build_context(False, state_dir=state)
    try:
        company = ctx.reference.entities[company_id]
        rows = {row["doc_id"]: row for row in window_rows(company, days) if not history.restricted(ctx, row["url"])}
        pages = []
        for row in rows.values():
            named = re.search(re.escape(company.name), row["text"], re.I)
            start = max(0, named.start() - 300) if named and row["kind"] == "pdf" else 0
            pages.append({"id": row["doc_id"], "site": row["site"], "date": row["published_at"][:10], "title": row["title"],
                          "characters": row["characters"], "text": row["text"][start:start + 900]})
        answer = client(base).complete("library-story-groups-v1", {"instructions": GROUP, "company": company.name,
                                                                   "pages": pages}, contains_internal_data=False)
        stories, used = [], set()
        for number, story in enumerate(answer["stories"], 1):
            read = [key for key in story.get("read") or [] if key in rows and key not in used][:3]
            used.update(read)
            same = [key for key in story.get("same") or [] if key in rows and key not in used]
            used.update(same)
            if read:
                stories.append({"id": f"s{number}", "name": story["name"], "read": read, "same": same})
        dropped = [{"id": row["id"], "url": rows[row["id"]]["url"], "reason": row.get("reason")}
                   for row in answer.get("drop") or [] if row.get("id") in rows and row["id"] not in used]
        missing = [key for key in rows if key not in used | {row["id"] for row in dropped}]
        for key in missing:                                  # a page the model forgot is read on its own
            stories.append({"id": f"s-{key}", "name": rows[key]["title"], "read": [key], "same": []})

        fetcher = lib.Fetcher(load_yaml("library.yaml")["fetch"])
        for story in stories:
            for key in story["read"]:
                row = rows[key]
                if row["kind"] == "pdf":
                    path = originals / (key + ".pdf")
                    path.write_bytes(fetcher.get(row["url"])[0])
                else:
                    path = originals / (key + ".html")
                    path.write_text(clean_page(row, company), encoding="utf-8")
                history.observe(ctx, {"url": row["url"], "title": row["title"], "company_id": company_id,
                                      "search_kind": "news", "published_at": row["published_at"],
                                      "published_precision": row.get("published_precision"),
                                      "published_source": row.get("published_source")})
                intake.submit(ctx, row["url"], how_found="public_upload", submitted_by="library",
                              claimed={"original_path": str(path), "final_url": row["url"], "title": row["title"],
                                       "company_id": company_id, "publisher": row["site"],
                                       "parent_only": row["status"] == "related"})
        sources = {key: {field: row.get(field) for field in ("url", "title", "site", "published_at")}
                   for key, row in rows.items()}
        (base / "stories.json").write_text(json.dumps({"company_id": company_id, "stories": stories, "dropped": dropped,
                                                       "sources": sources}, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        ctx.store.close()
    print("pages in window:", len(rows), "| stories:", len(stories), "| pages to read:", sum(len(s["read"]) for s in stories))
    for story in stories:
        print(f"  {story['id']} {story['name']} | read:", ", ".join(rows[k]["site"] for k in story["read"]),
              "| same:", ", ".join(rows[k]["site"] for k in story["same"]) or "-")
    for row in dropped:
        print("  dropped:", row["reason"], row["url"])


def pipeline(base):
    """Runs in its own process: the wider prompt and the parent-news rule are set here, not in the shared module."""
    from mi import research_insights as cards
    import run_pipeline
    company_id = json.loads((base / "stories.json").read_text(encoding="utf-8"))["company_id"]
    from mi.reference.registry import load_reference
    company = load_reference().entities[company_id]
    cards.INSTRUCTIONS += READING_EXTRA + f'subject_company: id "{company.id}", name "{company.name}".\n'
    cards.PROMPT_VERSION = "library-batch-prompt-v2"
    checked = cards._company

    def company_of(ctx, item, chunk, doc=None):
        result = checked(ctx, item, chunk, doc)
        if (isinstance(result, str) and doc is not None and doc.claimed.get("parent_only")
                and company.parent in cards.find_mentions(chunk.text, ctx.reference.entities)):
            return company.id, company.name
        return result
    cards._company = company_of
    sys.argv = ["run_pipeline.py", "sync", "--resume", "--state-dir", str(base / "state")]
    return run_pipeline.main()


def run(base):
    code = subprocess.run([sys.executable, "-u", __file__, "pipeline", "--name", base.name], cwd=ROOT,
                          env=dict(os.environ, MI_AUTO_APPROVE="1", MI_PUBLISH_PAGES="0")).returncode
    if code:
        sys.exit(code)
    (base / "edited.json").unlink(missing_ok=True)
    html(base)


def fix_trillions(text, quotes):
    """'VND 1.184 trillion' is 1.184 tỷ đồng in Vietnamese writing; the model sometimes writes '1.184 nghìn tỷ'."""
    def unit(match):
        return match[1] + " tỷ" if re.search(re.escape(match[1]) + r"\s+trillion", quotes) else match[0]
    return re.sub(r"(\d{1,3}\.\d{3})\s+nghìn tỷ", unit, text or "")


def fix_units(data):
    """Apply the same rule to every text and figure of the page ('2.145 trillion' was also read as 2,145,000 bn)."""
    quotes = " ".join(re.findall(r"\d{1,3}\.\d{3}\s+trillion", json.dumps(data, ensure_ascii=False)))
    wrong = {int(number.replace(".", "")) * 1000 for number in re.findall(r"(\d{1,3}\.\d{3})\s", quotes + " ")}

    def walk(node):
        if isinstance(node, dict):
            node = {key: walk(value) for key, value in node.items()}
            if isinstance(node.get("value"), (int, float)) and node["value"] in wrong:
                node["value"] = node["value"] / 1000
            return node
        if isinstance(node, list):
            return [walk(value) for value in node]
        return fix_trillions(node, quotes) if isinstance(node, str) else node
    return walk(data)


def shown(point, label):
    """A point as printed: no closing inference, and no quote when the scan's text layer is unreadable."""
    point = dict(point, **{key: fix_trillions(point[key], point["quote"] or "") for key in ("headline", "summary")})
    summary = re.sub(r"\s*Điều này cho thấy[^.]*\.", "", point["summary"] or "").strip()
    words = re.findall(r"\S+", point["quote"] or "")
    broken = [word for word in words if re.search(r"[A-Za-zÀ-ỹ]\d[a-zà-ỹ]|^\d[a-zà-ỹ]{1,}|[a-zà-ỹ]\d$", word)]
    if words and len(broken) / len(words) > 0.1:
        return dict(point, topic_label=label, quote=None,
                    summary=summary + " (Bản gốc là bản quét, chữ nhận dạng không rõ; mở bản gốc để đối chiếu.)")
    return dict(point, topic_label=label, summary=summary)


def merge_stories(base, data):
    """One article per story. The AI picks and orders points and writes the headline; quotes stay as they were checked."""
    plan = json.loads((base / "stories.json").read_text(encoding="utf-8"))
    news = data["dashboard"]["news"]
    by_url = {article["source"]["origin_url"]: article for article in news["articles"]}
    found = {}
    for story in plan["stories"]:
        articles = [by_url[plan["sources"][key]["url"]] for key in story["read"] if plan["sources"][key]["url"] in by_url]
        if articles:
            found[story["id"]] = (story, articles)
    cache = base / "edited.json"
    if cache.is_file():
        edited = json.loads(cache.read_text(encoding="utf-8"))
    else:
        edited = client(base).complete("library-story-merge-v1", {
            "instructions": MERGE, "labels": LABELS,
            "stories": [{"story": key, "name": story["name"], "points": [
                {"id": point["signal_id"], "company": point["company_id"], "headline": point["headline"],
                 "summary": point["summary"], "quote": point["quote"], "source": article["source"]["publisher"]}
                for article in articles for point in article["points"]]} for key, (story, articles) in found.items()]},
            contains_internal_data=False)
        cache.write_text(json.dumps(edited, ensure_ascii=False, indent=1), encoding="utf-8")
    result = []
    for row in edited["stories"]:
        if row.get("story") not in found:
            continue
        story, articles = found.pop(row["story"])
        points = {point["signal_id"]: point for article in articles for point in article["points"]}
        chosen = [points[key] for key in dict.fromkeys(row.get("points") or []) if key in points][:5]
        if not chosen:
            continue
        label = row.get("label") if row.get("label") in LABELS else "Khác"
        main = next(article for article in articles if chosen[0] in article["points"])
        read_urls = [article["source"]["origin_url"] for article in articles]
        others = [plan["sources"][key] for key in story["read"] + story["same"]
                  if plan["sources"][key]["url"] != main["source"]["origin_url"]]
        quotes = " ".join(point["quote"] or "" for point in chosen)
        main = dict(main, headline=fix_trillions(row["headline"], quotes), summary=fix_trillions(row["summary"], quotes), topic_id="other", topic_label=label, topics=[label],
                    points=[shown(point, label) for point in chosen], year=None, period_label="")
        main["company_ids"] = list(dict.fromkeys([plan["company_id"]] + [point["company_id"] for point in chosen]))
        main["company_id"] = plan["company_id"]
        main["source"] = dict(main["source"], also=[{"url": s["url"], "title": s["title"], "publisher": s["site"],
                                                     "read": s["url"] in read_urls} for s in others])
        result.append(main)
    if found:
        print("stories without an article:", ", ".join(story["name"] for story, _ in found.values()))
    news["articles"] = result
    return data


ALSO = """${s.also?.length ? `<div class="note" style="margin-top:6px"><b>Cùng đưa tin (${s.also.length}):</b> ${s.also.map(a => `<a href="${esc(externalHref(a.url))}" target="_blank" rel="noopener noreferrer" title="${esc(a.title)}">${esc(a.publisher)}</a>`).join(' · ')}</div>` : ''}
  </div></div>`;"""


def drop_unnamed_figures(base):
    """Figures of the batch company stay only when their passage or the page title names it (industry totals do not)."""
    from mi.core.storage import encode
    from mi.pipeline import build_context
    from mi.reference.entities import find_mentions
    company_id = json.loads((base / "stories.json").read_text(encoding="utf-8"))["company_id"]
    path = base / "state" / "review.json"
    review = json.loads(path.read_text(encoding="utf-8"))
    titles = {doc["id"]: doc.get("title") or "" for doc in review["documents"]}
    ctx, kept, dropped = build_context(False, state_dir=base / "state"), [], []
    try:
        for row in review["figure_decisions"]:
            passage = (ctx.store.get_record("chunks", row["chunk_id"]) or {}).get("text") or ""
            named = company_id in find_mentions(titles.get(row["document_id"], "") + "\n" + passage, ctx.reference.entities)
            (kept if row["company_id"] != company_id or named else dropped).append(row)
    finally:
        ctx.store.close()
    for row in dropped:
        print("figure dropped, company not named:", row["metric"], row["display_text"], "|", (row["source_wording"] or "")[:110])
    if dropped:
        path.write_text(encode(dict(review, figure_decisions=kept)), encoding="utf-8")


def html(base):
    import make_site
    drop_unnamed_figures(base)
    import server
    server.DATA = base                                      # the export goes to <base>/runs, not var/live/runs
    run_id = uuid4().hex
    (base / "state" / "editions.json").unlink(missing_ok=True)     # each batch is one edition, also when rebuilt
    counts = server.export_local(run_id, base / "state")
    print("export", {key: counts[key] for key in ("documents", "figures", "insights")})
    make_site.STATE, make_site.RUNS = base / "state", base / "runs"
    site = base / "site"
    sys.argv = ["make_site.py", "--run", run_id, "--out", str(site.relative_to(ROOT))]
    make_site.main()
    data = fix_units(merge_stories(base, json.loads((site / "data" / "latest.json").read_text(encoding="utf-8"))))
    (site / "data" / "latest.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (site / "data" / "latest.js").write_text(
        "window.MI_DATA = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";\n", encoding="utf-8")
    script = site / "market-intelligence.js"
    text = script.read_text(encoding="utf-8")
    for old, new in (("  </div></div>`;\n}\nconst articleMeta", "    " + ALSO + "\n}\nconst articleMeta"),
                     ("${esc(point.topic_label)} · ${esc(point.period_label)}", "${esc(point.topic_label)}"),
                     ("trích trong cùng một tài liệu;", "trích từ các nguồn cùng đưa tin;"),
                     ("Các ý chính khác trong tài liệu", "Chi tiết"), ("Cũng trong bài:", "Chi tiết:")):
        if text.count(old) != 1:
            sys.exit("market-intelligence.js changed, cannot place: " + old[:60])
        text = text.replace(old, new)
    script.write_text(text, encoding="utf-8")
    page = (site / "market-intelligence.html").read_text(encoding="utf-8")

    def code(name):
        return (site / name).read_text(encoding="utf-8").replace("</script", "<\\/script")

    logos = {}                                              # one file to send: pictures go inside it
    for logo in (site / "logos").iterdir():
        kind = mimetypes.guess_type(logo.name)[0]
        logos[logo.stem] = f"data:{kind};base64," + base64.b64encode(logo.read_bytes()).decode()
    for name in ("market-demo-config.js", "data/latest.js"):
        page = page.replace(f'<script src="./{name}"></script>', "<script>" + code(name) + "</script>")
    tag = '<script src="./market-intelligence.js" defer></script>'
    if page.count(tag) != 1:
        sys.exit("market-intelligence.html: script tag not found")
    page = page.replace(tag, "").replace("</body>", "<script>window.MI_LOGO_FILES = " + json.dumps(logos) + ";\n"
                                         + code("market-intelligence.js") + "</script>\n</body>")
    target = base / (base.name + ".html")
    target.write_text(page, encoding="utf-8")
    print("stories on the page:", len(data["dashboard"]["news"]["articles"]))
    print("HTML:", target, f"{target.stat().st_size / 1024:.0f} KB")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["prepare", "run", "html", "pipeline"])
    parser.add_argument("--name", required=True)
    parser.add_argument("--company", default="fe")
    parser.add_argument("--days", type=int, default=21)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", args.name):
        parser.error("--name: lower-case letters, digits and hyphens")
    base = LIBRARY / "runs" / args.name
    if args.action == "prepare":
        return prepare(base, args.company, args.days)
    return {"run": run, "html": html, "pipeline": pipeline}[args.action](base)


if __name__ == "__main__":
    raise SystemExit(main())
