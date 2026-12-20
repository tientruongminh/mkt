"""Build the public watchlist using C's coverage policy and source registry."""

from dataclasses import asdict

from mi.coverage import expectations


def load_watchlist(ctx) -> dict:
    expected = expectations.expected_documents(ctx)
    sources = [asdict(source) | {"id": source.domain}
               for source in ctx.reference.sources if source.access == "free"]
    companies = [{"id": entity.id, "name": entity.name, "aliases": entity.aliases}
                 for entity in [ctx.reference.benchmark(), *ctx.reference.competitors()]]
    return {"sources": sources, "companies": companies,
            "periods": ctx.settings.get("coverage", {}).get("periods", []),
            "expected_reports": [{
                key: row[key] for key in ("company_id", "report_type", "period", "required_sources")
            } for row in expected]}
