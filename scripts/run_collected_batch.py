"""Seed an isolated pipeline state with an already collected batch (pages.json), without fetching any page.

  .venv/bin/python scripts/run_collected_batch.py --pages <pages.json> --run-dir <new folder>
  then: scripts/run_pipeline.py sync --resume --state-dir <run folder>/state   (model calls)

Opened pages become one document each. Items whose page could not be opened share one list document, so a
card based on them is never presented as coming from the original page.
"""
import argparse
from html import escape
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mi.collector.published import record  # noqa: E402
from mi.core.models import Document  # noqa: E402
from mi.pipeline import build_context, run_stage  # noqa: E402

LIST_TITLE = "Danh sách tin FE CREDIT do người dùng cung cấp (chưa mở được trang gốc)"


def body_of(row):
    """Job ads: the job description. The employer's boilerplate, identical on every ad, is left out."""
    return (row.get("detail") if row.get("job") else row.get("text")) or ""


def page_html(title, lines):
    parts = "".join(f"<p>{escape(line.strip())}</p>" for line in lines if line.strip())
    return f'<html><head><meta charset="utf-8"><title>{escape(title)}</title></head><body><h1>{escape(title)}</h1>{parts}</body></html>'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    if (ROOT / "var/live") in [run_dir, *run_dir.parents]:
        sys.exit("refusing to write under var/live")
    rows = json.loads(args.pages.read_text(encoding="utf-8"))
    (run_dir / "input").mkdir(parents=True)                       # fails if this run already exists
    ctx = build_context(False, state_dir=run_dir / "state")
    unread, seeded = [], 0

    def add(key, title, html, url=None, published=None):
        path = run_dir / "input" / f"{key}.html"
        path.write_text(html, encoding="utf-8")
        claimed = {"original_path": str(path), "title": title, "language": "vi"}
        if url:
            claimed.update(final_url=url, publisher=urlsplit(url).hostname.replace("www.", ""))
        if published:
            claimed["published"] = published
        ctx.store.add_document(Document(id=f"doc-{key}", url=url, how_found="public_upload",
                                        submitted_by="collected_batch", claimed=claimed))
        if url and published:
            record(ctx, url, {"published_at": published, "published_precision": "day", "published_source": "page"})
        ctx.log.record("intake", f"doc-{key}", "submitted", "collected batch", actor="local")

    try:
        for number, row in enumerate(rows, 1):
            body = body_of(row)
            if len(body) <= 200:
                unread.append(f"Ngày {row['date']}: {row['fact']}")
                continue
            job, lines = row.get("job") or {}, body.split("\n")
            if job:
                lines.insert(0, f"Tin tuyển dụng của FE CREDIT: {job['title']}. Đăng lần đầu ngày {job['datePosted'][:10]}, "
                                f"hạn nộp hồ sơ ngày {job['validThrough'][:10]}.")
            add(f"batch-{number:02d}", row["title"], page_html(row["title"], lines), row["url"],
                (job.get("datePosted") or row["date"])[:10])
            seeded += 1
        if unread:
            add("batch-list", LIST_TITLE, page_html(LIST_TITLE, unread))
        for name in ("intake", "retrieval", "extraction", "validation"):      # no model call
            result = run_stage(ctx, name)
            print(name, result.seen, dict(result.moved), result.error or "")
        for doc in ctx.store.all_documents():
            print(doc.id, doc.status.value, doc.entity_ids, doc.reason_codes)
        print("pages", seeded, "list items", len(unread))
    finally:
        ctx.store.close()


if __name__ == "__main__":
    main()
