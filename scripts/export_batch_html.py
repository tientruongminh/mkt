"""Export an isolated pipeline run to one HTML file on the original bulletin front end, content unchanged.

  .venv/bin/python scripts/export_batch_html.py --run-dir <folder of run_collected_batch.py> --out <file.html>
"""
import argparse
import base64
from hashlib import sha256
import json
import mimetypes
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
WEB = ROOT / "app/web"                                            # read only


def payload(run_dir):
    """The same steps as app/server.py export_local, but written under run_dir."""
    from backend.sqlite_export import export_tables
    from backend.storage import LocalFiles, read_marker, read_table

    state = run_dir / "state"
    raw = (state / "review.json").read_bytes()
    review = json.loads(raw)
    batch = json.loads((state / "completed.json").read_text(encoding="utf-8"))["batch"]["id"]
    files = LocalFiles(state / "gold")
    marker = read_marker(files, batch)
    tables = {"gold_" + name: read_table(files, marker, name) for name in marker["tables"]}
    tables["review_figures"], tables["research_insights"] = review["figure_decisions"], review["research_insights"]
    snapshot = sha256(raw).hexdigest()
    data = export_tables(state, run_dir / "export", snapshot, batch, marker["completed_at"], tables,
                         export_version=sha256((snapshot + ":" + batch).encode()).hexdigest(), strict=True)
    # As make_site.py: evidence links point to the public original; a document without one gets no link.
    urls = {}
    for doc in review["documents"]:
        if doc.get("url", "") and doc.get("file_version_id"):
            urls[doc["file_version_id"].rsplit("-", 1)[-1]] = doc["url"]
    text = re.sub(r"\./evidence/([0-9a-f]{64})\.(?:pdf|txt)(?:#page=\d+)?", lambda m: urls.get(m[1], ""),
                  json.dumps(data, ensure_ascii=False))
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = payload(args.run_dir.resolve())
    script = (WEB / "market-intelligence.js").read_text(encoding="utf-8")
    page = (WEB / "market-intelligence.html").read_text(encoding="utf-8")
    logos = {logo.stem: f"data:{mimetypes.guess_type(logo.name)[0]};base64," + base64.b64encode(logo.read_bytes()).decode()
             for logo in (WEB / "logos").iterdir()}
    safe = lambda text: text.replace("</script", "<\\/script")
    for old, new in [
            ('<script src="./market-intelligence.js" defer></script>', ""),
            ('<script src="./market-demo-config.js"></script>',
             "<script>window.MI_STATIC = true;\nwindow.MI_DATA = " + data.replace("</", "<\\/") + ";</script>"),
            ("</body>", "<script>window.MI_LOGO_FILES = " + json.dumps(logos) + ";\n" + safe(script) + "</script>\n</body>")]:
        assert page.count(old) == 1, old
        page = page.replace(old, new)
    args.out.write_text(page, encoding="utf-8")
    print(args.out, f"{args.out.stat().st_size // 1024} KB")


main()
