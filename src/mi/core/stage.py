"""Run context shared by all stages, and the Stage contract.

A stage reads documents in one status, processes them, and moves them to the next status.
This makes each stage re-runnable on its own and lets the pipeline resume where it stopped.

Dry-run: items are passed through to the next status with a log entry; no sub-module logic is called.
Real run: `process()` is called; while modules are not designed it raises NotDesignedError.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from mi.core.decision_log import DecisionLog
from mi.core.llm import LLMClient
from mi.core.models import Document, utcnow
from mi.core.status import DocStatus
from mi.core.storage import MetadataStore, ObjectStore
from mi.reference.registry import Reference


@dataclass
class RunContext:
    settings: dict[str, Any]
    reference: Reference
    store: MetadataStore
    objects: ObjectStore
    log: DecisionLog
    llm: LLMClient
    dry_run: bool = True
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])


@dataclass
class StageResult:
    stage: str
    seen: int = 0
    moved: dict[str, int] = field(default_factory=dict)
    error: str | None = None

    def count(self, status: DocStatus | None) -> None:
        key = status.value if status else "unchanged"
        self.moved[key] = self.moved.get(key, 0) + 1


class Stage(ABC):
    name: str = ""
    module: str = ""                       # module number in the design (M3, M4, ...)
    consumes: DocStatus = DocStatus.SUBMITTED
    produces: DocStatus | None = None      # None = side stage, status unchanged
    calls: list[str] = []                  # sub-module functions, in call order (documentation + `stages` command)

    def run(self, ctx: RunContext) -> StageResult:
        result = StageResult(stage=self.name)
        for queued in ctx.store.documents_with_status(self.consumes):
            try:
                with ctx.store.transaction():
                    doc = ctx.store.get_document(queued.id)
                    if doc.status != self.consumes:
                        continue
                    result.seen += 1
                    if ctx.dry_run:
                        new_status = self.produces
                        ctx.log.record(self.name, doc.id, "dry_run_pass", "skeleton pass-through")
                    else:
                        from mi.integration import checkpoint

                        new_status = self.process(ctx, doc)
                        checkpoint(ctx, self.name, doc)
                        ctx.log.record(self.name, doc.id, "checkpoint", (new_status or doc.status).value,
                                       run_id=ctx.run_id, previous=self.consumes.value)
                        ctx.store.put_record("checkpoints", f"{self.name}:{doc.id}", {
                            "stage": self.name, "document_id": doc.id, "run_id": ctx.run_id,
                            "status": (new_status or doc.status).value, "completed_at": utcnow(),
                        })
                    if new_status is not None:
                        doc.status = new_status
                    ctx.store.save_document(doc)
                result.count(new_status)
            except Exception as exc:
                # One document's failure (gateway 503, bad file) must not stop the others or the run:
                # it keeps its status, so the next run retries it.
                message = (str(exc) or type(exc).__name__)[:300]
                ctx.log.record(self.name, queued.id, "failed", message, run_id=ctx.run_id)
                result.moved["failed"] = result.moved.get("failed", 0) + 1
                print(f"  {self.name:<11} ERROR    document={queued.id} {message}", flush=True)
        return result

    @abstractmethod
    def process(self, ctx: RunContext, doc: Document) -> DocStatus | None:
        """Real processing of one document. Returns its new status (None = unchanged)."""
