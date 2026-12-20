"""Local PDF OCR with explicit availability and review signals."""

import os
from pathlib import Path

import pymupdf

DPI = 220            # scanned documents: small Vietnamese print needs this to keep its diacritics
DPI_BORN_DIGITAL = 150   # picture pages inside a text PDF (charts, covers): large print, half the pixels


def ocr_setup(ctx, language):
    """(tessdata folder, Tesseract languages, None) or (None, None, error code) for this document."""
    settings = ctx.settings.get("package_a", {})
    tessdata = settings.get("tessdata") or os.getenv("TESSDATA_PREFIX")
    if not tessdata:
        try:
            tessdata = pymupdf.get_tessdata()
        except RuntimeError:
            return None, None, "ocr_unavailable"
    languages = "vie+eng" if language in {None, "vi"} else "eng"
    if not all((Path(tessdata) / f"{lang}.traineddata").is_file() for lang in languages.split("+")):
        return None, None, "ocr_language_data_missing"
    return str(tessdata), languages, None


def ocr_textpage(page, tessdata, languages, dpi=DPI):
    """(OCR text page, None) or (None, "ocr_failed")."""
    try:
        return page.get_textpage_ocr(language=languages, dpi=dpi, full=True, tessdata=tessdata), None
    except RuntimeError:
        return None, "ocr_failed"


def ocr_page(ctx, page, language, dpi=DPI):
    tessdata, languages, error = ocr_setup(ctx, language)
    if error:
        return None, error
    return ocr_textpage(page, tessdata, languages, dpi)
