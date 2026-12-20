# Market Intelligence

Tracks Vietnamese consumer-finance lenders: Home Credit as the benchmark, plus FE CREDIT, HD SAISON, Mcredit and others. Each run:

- collects public news and reports;
- extracts figures and insights with AI;
- checks every figure and insight against its source quote;
- publishes a dashboard, on this machine and on GitLab Pages, and Gold Parquet tables for Hadoop.

Full architecture, in Vietnamese: [docs/KIEN_TRUC_HE_THONG.md](docs/KIEN_TRUC_HE_THONG.md).
Handover, setup on the Jupyter server and scheduling, in Vietnamese: [docs/BAN_GIAO.md](docs/BAN_GIAO.md).

## Layout

```
config/        pipeline configuration (sources, entities, indicators, settings)
src/mi/        pipeline package: collector → intake → retrieval → extraction → validation
               → coverage → mapping → verify → publish, plus insights, funnel, eval
app/           local server (server.py), UI JSON builder (backend/), web front end (web/)
scripts/       command-line entry points (run_pipeline, make_site, publish_pages, run_live.ps1)
deploy/        Hadoop handoff, Hive SQL, notebook UI push, GitLab Pages template (pages/)
eval/          golden set and evaluation results
vendor/        OCR language data (tessdata)
docs/          architecture documents
var/           generated: live/ (real state, runs), site/ (static build), pages/ (GitLab Pages clone)
private/       encrypted API key                      (not in git, never share)
```

## Run locally

```powershell
scripts\run_live.ps1            # asks for the gateway API key once, then stores it encrypted in private\
```

Open http://127.0.0.1:8765/live.html and click **Chạy**. After a successful run:

1. The dashboard at http://127.0.0.1:8765/market-intelligence.html shows the new edition.
2. `scripts/publish_pages.py` pushes the static site to GitLab Pages (repo `Trang.NguyenTH39/Market-Intelligent-demo`, local clone in `var/pages/`). Only the front end and its JSON are pushed, never code or raw data. To turn this off, set `MI_PUBLISH_PAGES=0`.

3. The report writer (`python -m mi.report`) reads the run and earlier reports and writes the weekly report, quiz and flashcards to `var/live/reports/`. About 8 model calls a week, cached; `MI_REPORT_AI=0` builds it from data only, `MI_REPORT=0` skips it.
4. The report site is at http://127.0.0.1:8765/v2/index.html and the run checklist at http://127.0.0.1:8765/v2/chay-pipeline.html (start a run there and watch each step tick). GitLab Pages gets the same site under `v2/`.

For a single run without the browser, for example from a scheduler: `python app/server.py --once`. It needs `OPENAI_API_KEY` set in the environment.

To only look at the UI and saved reports (no run dependencies, no API key): `python app/server.py --view`, then open http://127.0.0.1:8765/v2/.

## Other commands

| Command | Purpose |
|---|---|
| `python scripts/run_pipeline.py sync --state-dir var/live/state --limit 2` | Run the pipeline only, without the UI export |
| `python scripts/make_site.py` | Build the static site in `var/site/`. Only sources with `access: free` in `config/sources.yaml` are included. |
| `python scripts/publish_pages.py [--no-push]` | Build the site, then commit and push it to the Pages repository |
| `python -m mi.eval` (run with `src` on `PYTHONPATH`) | Score the pipeline against the golden set |
| `python -m mi.report --run-dir var/live/runs/<id> --out var/live/reports --kind week [--no-ai]` (with `src` on `PYTHONPATH`) | Write one report (week, month, year or day) from a finished run |
| `python -m unittest discover tests` | Offline tests for the report writer, server routes, vision reading and AI triage |

AI settings added with the report work (`config/settings.yaml`): `extraction.vision` and `vision_pages_per_document` (scanned pages Tesseract cannot read; their figures always go to human review), `mapping.ai_triage_chunks` (numeric passages the keyword list misses). `MI_VISION_MODEL` picks a vision model if the default gateway model cannot read images.

## If var/pages is missing (new machine)

```
git clone git@git.homecredit.net:Trang.NguyenTH39/Market-Intelligent-demo.git var/pages
git -C var/pages config core.sshCommand "ssh -i ~/.ssh/id_ed25519_homecredit -o IdentitiesOnly=yes"
```

## Rules

- Never commit `private/`, `.env`, the API key or any `.xlsx` file. FiinGroup data is confidential.
- Run experiments on a copy of `var/live/state`, not on the real state.
