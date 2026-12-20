"""M3 intake stage."""

from mi.core.stage import Stage
from mi.core.status import DocStatus
from mi.intake import intake, source_registry


class IntakeStage(Stage):
    name = "intake"
    module = "M3"
    consumes = DocStatus.SUBMITTED
    produces = DocStatus.QUEUED
    calls = ["intake.normalise_url", "source_registry.lookup"]

    def process(self, ctx, doc):
        if doc.url:
            doc.url = intake.normalise_url(doc.url)
        source = source_registry.lookup(ctx, doc.url or "")
        if source:
            doc.access = source.access
            doc.publisher = source.publisher
        ctx.log.record(self.name, doc.id, "queued", "submission registered")
        return DocStatus.QUEUED
