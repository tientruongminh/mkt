"""Main pipeline: the order in which module stages are called.

    intake (M3) -> retrieval (M4) -> extraction (M5) -> validation (M6) -> coverage (M7, side stage)
    -> mapping (M8) -> verify (M9) -> publish (M10)

The collector (M12) runs separately and feeds intake. Snapshots (M10) are a manual action.
Each stage picks up documents by status, so any stage can be re-run alone and a run can resume.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from mi.core.config import load_settings
from mi.core.decision_log import DecisionLog
from mi.core.llm import LLMClient
from mi.core.models import Document, utcnow
from mi.core.stage import RunContext, Stage, StageResult
from mi.core.storage import build_stores
from mi.coverage.stage import CoverageStage
from mi.extraction.stage import ExtractionStage
from mi.intake import intake
from mi.intake.stage import IntakeStage
from mi.mapping.stage import MappingStage
from mi.publish.stage import PublishStage
from mi.reference.registry import load_reference
from mi.retrieval.stage import RetrievalStage
from mi.validation.stage import ValidationStage
from mi.verify.stage import VerifyStage

STAGES: list[Stage] = [
    IntakeStage(),
    RetrievalStage(),
    ExtractionStage(),
    ValidationStage(),
    CoverageStage(),
    MappingStage(),
    VerifyStage(),
    PublishStage(),
]


def get_stage(name: str) -> Stage:
    for stage in STAGES:
        if stage.name == name:
            return stage
    raise KeyError(f"unknown stage '{name}'. Known: {', '.join(s.name for s in STAGES)}")


def build_context(dry_run: bool = True, config_dir: Path | None = None,
                  state_dir: Path | None = None) -> RunContext:
    settings = load_settings(config_dir)
    reference = load_reference(config_dir)
    problems = reference.check()
    if problems:
        raise ValueError("config problems:\n  " + "\n  ".join(problems))
    if dry_run:
        settings["storage"] = {"backend": "memory"}
    elif state_dir is not None:
        settings["storage"] = {"backend": "local", "directory": str(state_dir.resolve())}
    store, objects = build_stores(settings)
    return RunContext(settings=settings, reference=reference, store=store, objects=objects,
                      log=DecisionLog(store), llm=LLMClient(settings), dry_run=dry_run)


def run_stage(ctx: RunContext, name: str) -> StageResult:
    stage = get_stage(name)
    try:
        result = stage.run(ctx)
    except Exception as exc:
        result = StageResult(stage=stage.name, error=str(exc) or type(exc).__name__)
        ctx.log.record(stage.name, ctx.run_id, "failed", result.error)
    if not ctx.dry_run:
        ctx.store.put_record("stage_results", f"{ctx.run_id}:{name}", asdict(result) | {
            "run_id": ctx.run_id, "finished_at": utcnow(),
        })
    return result


def run_all(ctx: RunContext, *, on_start: Callable[[str], None] | None = None,
            on_result: Callable[[StageResult], None] | None = None) -> list[StageResult]:
    """Run stages in order, reporting progress and stopping at the first failure."""
    results: list[StageResult] = []
    for stage in STAGES:
        if on_start is not None:
            on_start(stage.name)
        result = run_stage(ctx, stage.name)
        results.append(result)
        if on_result is not None:
            on_result(result)
        if result.error:
            break
    return results


def seed_demo_document(ctx: RunContext) -> Document:
    """One fake submission so the dry-run shows a document travelling through every stage."""
    return intake.submit(ctx, "https://example.invalid/demo-annual-report.pdf",
                         how_found="demo", submitted_by="skeleton", claimed={"entity": "fe", "period": "FY2025"})
