"""Load archived originals and recorded failures from a pilot manifest."""

import csv
from pathlib import Path

from mi.core.status import DocStatus
from mi.intake import intake


def load_baseline(ctx, path: Path, source_ids=None, *, refresh=False) -> int:
    path = path.resolve()
    loaded = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if source_ids and row["id"] not in source_ids:
                continue
            claims = dict(row)
            if row["status"] == "downloaded":
                original = (path.parent / row["local_file"]).resolve()
                if not original.is_relative_to(path.parent):
                    raise ValueError(f"Manifest file outside archive: {row['id']}")
                claims["original_path"] = str(original)
            elif refresh:
                claims["retry_remote"] = True
            doc = intake.submit(ctx, row["url"], how_found="manifest",
                                submitted_by="baseline", claimed=claims)
            if doc.claimed != claims or refresh:
                doc.claimed = claims
                if doc.status != DocStatus.SUBMITTED:
                    doc.status = DocStatus.QUEUED
                ctx.store.save_document(doc)
            loaded += 1
    return loaded
