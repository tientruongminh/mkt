"""M7 - Coverage stage (side stage): reads ACCEPTED documents, does not change their status.

Runs once per pipeline run, not per document.
"""

from __future__ import annotations

from mi.core.models import Document
from mi.core.stage import RunContext, Stage, StageResult
from mi.core.status import DocStatus
from mi.coverage import expectations, gaps


class CoverageStage(Stage):
    name = "coverage"
    module = "M7"
    consumes = DocStatus.ACCEPTED
    produces = None
    calls = ["expectations.expected_documents", "gaps.compare", "gaps.send_to_collector"]

    def run(self, ctx: RunContext) -> StageResult:
        result = StageResult(stage=self.name, seen=len(ctx.store.documents_with_status(self.consumes)))
        if ctx.dry_run:
            ctx.log.record(self.name, f"run-{ctx.run_id}", "dry_run_pass", "skeleton: coverage not evaluated")
            return result
        with ctx.store.transaction():
            found = gaps.compare(ctx, expectations.expected_documents(ctx))
            gaps.send_to_collector(ctx, found)
        result.moved["gaps"] = len(found)
        return result

    def process(self, ctx: RunContext, doc: Document) -> DocStatus | None:
        return None
