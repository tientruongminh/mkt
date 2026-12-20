"""Read the pilot's explicit report calendar and source requirements."""

from datetime import date


def expected_documents(ctx) -> list[dict]:
    policy = ctx.settings.get("coverage", {})
    companies = {ctx.reference.benchmark().id, *(entity.id for entity in ctx.reference.competitors())}
    expected = {}
    for row in policy.get("expected_reports", []):
        key = row["company_id"], row["report_type"], row["period"]
        if key[0] not in companies or not all(key) or key in expected:
            raise ValueError(f"invalid or duplicate expected report: {key}")
        sources = row["required_sources"]
        if not isinstance(sources, list) or any(not isinstance(s, str) or not s.strip() for s in sources):
            raise ValueError(f"invalid required_sources for {key}")
        due = row.get("due_on")
        expected[key] = row | {"due_on": date.fromisoformat(str(due)) if due else None,
                               "required_sources": sorted(set(sources))}
    return [expected[key] for key in sorted(expected)]
