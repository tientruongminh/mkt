"""Local PDF OCR with explicit availability and review signals."""

import os
from pathlib import Path

import pymupdf


def ocr_page(ctx, page, language):
    settings = ctx.settings.get("package_a", {})
    tessdata = settings.get("tessdata") or os.getenv("TESSDATA_PREFIX")
    if not tessdata:
        try:
            tessdata = pymupdf.get_tessdata()
        except RuntimeError:
            return None, "ocr_unavailable"
    languages = "vie+eng" if language in {None, "vi"} else "eng"
    if not all((Path(tessdata) / f"{lang}.traineddata").is_file() for lang in languages.split("+")):
        return None, "ocr_language_data_missing"
    try:
        return page.get_textpage_ocr(language=languages, dpi=220, full=True,
                                     tessdata=str(tessdata)), None
    except RuntimeError:
        return None, "ocr_failed"
