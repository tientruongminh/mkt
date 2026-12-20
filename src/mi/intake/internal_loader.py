"""Register an internal PDF for local processing."""

from pathlib import Path

from mi.intake import intake


def load_internal(ctx, path: Path) -> int:
    intake.submit(ctx, None, how_found="internal", submitted_by="analyst",
                  claimed={"original_path": str(path.resolve()), "company_id": "hc"},
                  is_internal=True)
    return 1
