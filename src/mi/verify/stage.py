"""M9 - Check a mapped document and route each figure independently."""

from mi.core.stage import Stage
from mi.core.status import DocStatus
from mi.mapping.records import key
from mi.verify import checks, conflicts, review_queue


class VerifyStage(Stage):
    name = "verify"
    module = "M9"
    consumes = DocStatus.MAPPED
    produces = DocStatus.VERIFIED
    calls = ["checks.run_checks", "conflicts.detect", "review_queue.route"]

    def process(self, ctx, doc):
        if not ctx.objects.exists(key(ctx, doc, "decisions")):
            checked = checks.run_checks(ctx, doc)
            found = conflicts.detect(ctx, checked)
            review_queue.route(ctx, doc, checked, found)
        return DocStatus.VERIFIED
