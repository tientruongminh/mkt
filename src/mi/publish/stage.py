"""M10: commit one completed edition and its document checkpoints together."""

from __future__ import annotations

from mi.core.models import Document, utcnow
from mi.core.stage import RunContext, Stage, StageResult
from mi.core.status import DocStatus
from mi.publish import aggregate, sink, ui_contract


class PublishStage(Stage):
    name = "publish"
    module = "M10"
    consumes = DocStatus.VERIFIED
    produces = DocStatus.PUBLISHED
    calls = ["aggregate.build_cells", "ui_contract.build_tables", "sink.write_tables"]

    def run(self, ctx: RunContext) -> StageResult:
        if ctx.dry_run:
            return super().run(ctx)
        result = StageResult(stage=self.name)
        with ctx.store.transaction():
            verified = ctx.store.documents_with_status(self.consumes)
            result.seen = len(verified)
            cells, decisions = aggregate.build_cells(ctx)
            tables = ui_contract.build_tables(ctx, cells, decisions)
            batch = sink.write_tables(ctx, tables)
            published_ids = {row["document_id"] for row in tables["lineage"]}
            for doc in verified:
                if doc.id not in published_ids:
                    result.count(None)
                    continue
                doc.status = self.produces
                ctx.store.save_document(doc)
                result.count(self.produces)
                ctx.log.record(self.name, doc.id, "checkpoint", self.produces.value, batch_id=batch["id"])
                ctx.store.put_record("checkpoints", f"{self.name}:{doc.id}", {
                    "stage": self.name, "document_id": doc.id, "run_id": ctx.run_id,
                    "batch_id": batch["id"], "status": self.produces.value, "completed_at": utcnow(),
                })
            ctx.store.put_record("publication_runs", ctx.run_id, {"batch_id": batch["id"], "run_id": ctx.run_id})
        return result

    def process(self, ctx: RunContext, doc: Document) -> DocStatus | None:
        raise RuntimeError("publish uses one batch for the entire run")
