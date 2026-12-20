"""Collect everything public about one or more companies into var/library/library.jsonl.

  .venv/bin/python scripts/collect_library.py --company fe --no-search       step 1 only: fixed sources, free
  .venv/bin/python scripts/collect_library.py --company fe hds mc            step 1, then the open search (paid)
  .venv/bin/python scripts/collect_library.py --company fe --history         everything since 2023, topic by topic (paid)
  .venv/bin/python scripts/collect_library.py --company fe --linkedin-only   LinkedIn through the search index (paid)
  .venv/bin/python scripts/collect_library.py --company fe --plan            print the queries, call nothing
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mi.collector import library as lib                      # noqa: E402
from mi.core.config import load_settings, load_yaml          # noqa: E402
from mi.reference.registry import load_reference             # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--company", required=True, nargs="+")
    parser.add_argument("--history", action="store_true", help="since search.since instead of the last recent_days")
    parser.add_argument("--out", default=str(ROOT / "var" / "library"))
    parser.add_argument("--max-queries", type=int, help="per company")
    parser.add_argument("--seed-state", default=str(ROOT / "var" / "live" / "state"), help="read only")
    parser.add_argument("--seed-file", action="append", default=[], help="earlier link list (.jsonl)")
    parser.add_argument("--no-fixed", action="store_true", help="skip the fixed sources")
    parser.add_argument("--no-search", action="store_true", help="skip the paid open search")
    parser.add_argument("--linkedin-only", action="store_true")
    parser.add_argument("--retry-errors", action="store_true")
    parser.add_argument("--plan", action="store_true")
    args = parser.parse_args()

    config, reference = load_yaml("library.yaml"), load_reference()
    unknown = [company_id for company_id in args.company if company_id not in reference.entities]
    if unknown:
        parser.error(f"unknown company id: {', '.join(unknown)}")
    companies = [reference.entities[company_id] for company_id in dict.fromkeys(args.company)]
    if args.plan:
        since, until, _ = lib.search_window(config["search"], args.history)
        for company in companies:
            for topic, rule in lib.asks(config, args.history).items():
                print(f"[{company.id}/{topic}] " + lib.company_query(company, rule["ask"], since,
                                                                    rule.get("language") == "en", until=until))
        return 0
    library = lib.Library(args.out)
    if not args.linkedin_only:
        state = args.seed_state if (Path(args.seed_state) / "metadata.sqlite3").is_file() else None
        for company in companies:
            print(f"{company.id} known links added:", lib.seed(library, company, reference, config["fetch"],
                                                               state=state, files=args.seed_file), flush=True)
        if not args.no_fixed:
            print("fixed sources:", dict(lib.scan_fixed(library, companies, reference, config)), flush=True)
            lib.fetch_all(library, reference, config["fetch"])       # read first, so the search knows what is held
    if not args.no_search:
        from mi.core.llm import LLMClient
        settings = load_settings()
        settings["storage"] = {"backend": "local", "directory": args.out}      # token log next to the library
        client = LLMClient(settings)
        for company in companies:
            if args.linkedin_only:
                found = lib.search_linkedin(library, client, company, config)
            else:
                found = lib.search_company(library, client, company, config, max_queries=args.max_queries,
                                           history=args.history)
            print(f"{company.id} {'linkedin' if args.linkedin_only else 'search'}:", dict(found), flush=True)
    lib.fetch_all(library, reference, config["fetch"], retry=args.retry_errors)
    for company in companies:
        print(company.id, json.dumps(lib.summary(library, company.id, config["search"]["recent_days"]),
                                     ensure_ascii=False, indent=1))
    print("Library:", library.file)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
