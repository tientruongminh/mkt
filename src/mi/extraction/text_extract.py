"""Read PDFs by physical page and retain positions, labels and headings."""

from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from dataclasses import asdict
from inspect import signature
import multiprocessing
import os
import re

from bs4 import BeautifulSoup
import pymupdf
from pymupdf.table import find_tables

from mi.core.models import Page
from mi.extraction import ocr as _ocr
from mi.extraction.ocr import ocr_page
from mi.intake.artifacts import current

_UNIT = re.compile(r"(?:Đơn\s*vị\s*:\s*[^\n]+|\bVND\s+(?:thousand|million|billion|trillion|tn|bn)\b)", re.I)
_PERIOD = re.compile(r"\b(?:20\d{2}|[1-4]Q[ -]\d{2}|Q[1-4][ -]\d{2})\b", re.I)
_NOTE = re.compile(r"^(?:Nguồn|Chú thích|Source|Notes?)\s*:", re.I)
_TABLE_OPTIONS = {"use_layout": False} if "use_layout" in signature(find_tables).parameters else {}


def blocks_from(page, textpage=None):
    return [{"bbox": [round(v, 2) for v in raw[:4]], "text": raw[4].strip()}
            for raw in page.get_text("blocks", textpage=textpage, sort=True)
            if raw[6] == 0 and raw[4].strip()]


def lines_from(page, textpage=None):
    for block in page.get_text("dict", flags=pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES,
                               textpage=textpage)["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = " ".join(span["text"].strip() for span in spans).strip()
            if text:
                yield {"text": text, "bbox": line["bbox"], "size": max(span["size"] for span in spans)}


def rectangle_area(rect):
    # Coordinate arithmetic also supports Rect versions without get_area().
    return max(0.0, rect.x1 - rect.x0) * max(0.0, rect.y1 - rect.y0)


def needs_ocr(page, text):
    useful = sum(char.isalnum() for char in text)
    garbled = text.count("\ufffd") + text.count("(cid:")
    if useful >= 35 and garbled * 5 <= useful:
        return False
    return any(rectangle_area(pymupdf.Rect(info["bbox"]) & page.rect) > 0.15 * rectangle_area(page.rect)
               for info in page.get_image_info())


def repeated_blocks(pdf):
    """Text that repeats on many pages (site menu, header, footer) says nothing about a page's content."""
    if pdf.page_count < 3:
        return set()
    counts = {}
    for page in pdf:
        for text in {block["text"] for block in blocks_from(page)}:
            counts[text] = counts.get(text, 0) + 1
    floor = max(3, int(pdf.page_count * 0.3))
    return {text for text, count in counts.items() if count >= floor}


def printed_label(page, blocks, width, height):
    match = re.findall(r"\|\s*(\d{1,4})\s*$", "\n".join(b["text"] for b in blocks), re.M)
    if match:
        return match[-1]
    labels = []
    for block in blocks:
        left, top, right, bottom = block["bbox"]
        if top < height * .08 or bottom > height * .92 or left < width * .06 or right > width * .94:
            candidates = re.findall(r"^\s*(\d{1,4})\s*$", block["text"], re.M)
            labels.extend(n for n in candidates if int(n) < 1000)
    if labels:
        return "–".join(dict.fromkeys(labels))
    label = page.get_label()
    return label or None


def extract_tables(page, blocks, method):
    notes = [b["text"] for b in blocks if _NOTE.match(b["text"])]
    unit = next((match.group() for b in blocks if len(b["text"]) < 50
                 if (match := _UNIT.search(b["text"]))), None)
    results = []
    if method == "pdf_text" and len(blocks) >= 8:
        drawings = page.get_drawings()
        # Native tables require ruling lines. Vector-heavy illustrations are handled as charts.
        has_grid = any(item[0] == "l" for drawing in drawings for item in drawing["items"])
        if has_grid and len(drawings) < 1800:
            try:
                finder = page.find_tables(paths=drawings, **_TABLE_OPTIONS)
                if finder is None:
                    return results, ["table_detection_failed"]
                for table in finder.tables:
                    rows = table.extract()
                    if len(rows) < 2 or table.col_count < 2 or not any(
                        len([cell for cell in row if cell and cell.strip()]) >= 2 for row in rows[1:]
                    ):
                        continue
                    headers = list(table.header.names)
                    results.append({"bbox": list(table.bbox), "rows": rows,
                                    "column_labels": headers, "unit": unit, "footnotes": notes})
            except (TypeError, ValueError, RuntimeError, IndexError):
                return results, ["table_detection_failed"]
    if method == "ocr":
        # OCR commonly returns each scanned table row as a distinct text block.
        header = next((b for b in blocks if len(set(_PERIOD.findall(b["text"]))) >= 2
                       and re.search(r"Chỉ\s*tiêu|Kỳ\s*trước", b["text"], re.I)), None)
        if header:
            row_blocks = [b for b in blocks if b is not header and
                          re.search(r"\([^)]{1,25}\)", b["text"]) and "\n" in b["text"]
                          and re.search(r"\d[.,]\d", b["text"].split("\n", 1)[1])]
            if row_blocks:
                headers = list(dict.fromkeys(_PERIOD.findall(header["text"])))
                rows = [["", *headers]]
                for block in row_blocks:
                    name, values = block["text"].split("\n", 1)
                    rows.append([name, *re.findall(r"[-+]?\d+(?:[.,]\d+)*%?", values)])
                results.append({"bbox": None, "rows": rows, "column_labels": headers,
                                "unit": "per row", "footnotes": notes})
    return results, []


# Native table detection costs ~0.7 s per ruled page, about 95% of extraction time on a long report,
# so it runs in worker processes. Each worker opens its own copy of the PDF (PyMuPDF is not thread-safe).
_PARALLEL_MIN_PAGES = 8
_COPY_BUDGET_BYTES = 2 << 30  # every worker holds one copy of the file
_PARALLEL_MIN_OCR = 3         # fewer OCR pages are not worth starting worker processes
_worker_pdf = None
STATS = {}                    # last PDF read: pages, OCR pages, vision pages (for the run log)


def _open_worker_pdf(data, quiet=False):
    global _worker_pdf
    _worker_pdf = pymupdf.open(stream=data, filetype="pdf")
    if quiet:
        # Tesseract prints "Image too small to scale!!" for every speck it tries to read as a line;
        # harmless, but it buries the run log. Only this worker process's stderr is silenced.
        try:
            null = os.open(os.devnull, os.O_WRONLY)
            os.dup2(null, 2)
        except OSError:
            pass


def _ocr_of(job):
    numbers, tessdata, languages, dpi = job
    results = []
    for number in numbers:
        textpage, error = _ocr.ocr_textpage(_worker_pdf[number], tessdata, languages, dpi)
        results.append((number, None if error else blocks_from(_worker_pdf[number], textpage), error))
    return results


def _native_tables_of(numbers):
    results = []
    for number in numbers:
        page = _worker_pdf[number]
        results.append((number, extract_tables(page, blocks_from(page), "pdf_text")))
    return results


def table_workers(ctx, size, page_count):
    """Worker processes for one file: runtime.extraction_workers, 0 = one per CPU core."""
    configured = int(ctx.settings.get("runtime", {}).get("extraction_workers", 0) or 0)
    workers = configured if configured > 0 else (os.cpu_count() or 1)
    return max(1, min(workers, page_count, _COPY_BUDGET_BYTES // max(size, 1)))


def native_tables(ctx, data, page_count):
    """{page index: (tables, warnings)} as extract_tables gives for a text page; {} = detect inline."""
    workers = table_workers(ctx, len(data), page_count)
    if workers < 2 or page_count < _PARALLEL_MIN_PAGES:
        return {}
    # Interleave pages so the table-heavy part of a report is shared by every worker.
    groups = workers * 4
    work = [list(range(start, page_count, groups)) for start in range(min(groups, page_count))]
    try:
        # spawn, not fork: the parent holds an open SQLite connection and may run threads.
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                                 initializer=_open_worker_pdf, initargs=(data,)) as pool:
            return {number: result for batch in pool.map(_native_tables_of, work) for number, result in batch}
    except (OSError, BrokenProcessPool, RuntimeError, ValueError) as exc:
        print(f"  extraction  WARN     parallel table detection unavailable, reading pages in turn: "
              f"{type(exc).__name__}: {exc}", flush=True)
        return {}


def useful_chars(text):
    return sum(char.isalnum() for char in text)


def ocr_pages(ctx, data, pdf, numbers, language, dpi):
    """{page index: (OCR blocks or None, error or None)} for the pages that need OCR.

    Three pages or more are read in worker processes, one page per core at a time; Tesseract is the
    slowest step of extraction and a long annual report can have dozens of picture pages."""
    if not numbers:
        return {}
    workers = table_workers(ctx, len(data), len(numbers))
    if workers >= 2 and len(numbers) >= _PARALLEL_MIN_OCR:
        tessdata, languages, error = _ocr.ocr_setup(ctx, language)
        if error:
            return {number: (None, error) for number in numbers}
        work = [(numbers[start::workers], tessdata, languages, dpi) for start in range(workers)]
        try:
            with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                                     initializer=_open_worker_pdf, initargs=(data, True)) as pool:
                return {number: (blocks, error) for batch in pool.map(_ocr_of, work)
                        for number, blocks, error in batch}
        except (OSError, BrokenProcessPool, RuntimeError, ValueError) as exc:
            print(f"  extraction  WARN     parallel OCR unavailable, reading pages in turn: "
                  f"{type(exc).__name__}: {exc}", flush=True)
    results = {}
    for number in numbers:
        page = pdf[number]
        textpage, error = ocr_page(ctx, page, language) if dpi == _ocr.DPI else ocr_page(ctx, page, language, dpi)
        results[number] = (None, error) if error else (blocks_from(page, textpage), None)
    return results


def pdf_date(pdf):
    """Publication date of an open PDF: a dateline on page 1-2, else CreationDate/ModDate, or None."""
    from mi.collector.published import from_pdf_meta, from_text
    text = "\n".join(pdf[number].get_text() for number in range(min(2, pdf.page_count)))
    return from_text(text) or from_pdf_meta(pdf.metadata)


def _record_date(ctx, doc, pdf):
    if not doc.url or doc.is_internal:
        return
    try:
        from mi.collector.published import record
        record(ctx, doc.url, pdf_date(pdf))
    except (RuntimeError, ValueError, KeyError):
        pass                             # a date is optional; never fail extraction for it


def _may_use_vision(ctx, doc):
    from mi.core.status import SourceType, ValueType
    return not (doc.is_internal or doc.how_found == "internal" or doc.value_type == ValueType.INTERNAL
                or doc.source_type == SourceType.INTERNAL or getattr(ctx, "dry_run", False)
                or not hasattr(getattr(ctx, "llm", None), "complete_vision"))


def extract_pdf(ctx, doc, data):
    from mi.extraction import vision
    use_vision, vision_budget = vision.settings(ctx)
    use_vision = use_vision and vision_budget > 0 and _may_use_vision(ctx, doc)
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        _record_date(ctx, doc, pdf)
        outline = pdf.get_toc()
        section = []
        headings = {}
        for level, title, page_no in outline:
            if page_no >= 1:
                headings.setdefault(page_no, []).append((level, title))
        boilerplate = repeated_blocks(pdf)
        detected = native_tables(ctx, data, pdf.page_count)
        # Pass 1: native text of every page; then OCR (in parallel) where a page has none; scanned
        # pages OCR cannot read are rendered for the vision model (read together, before pass 2).
        native, scanned = [], []
        for page in pdf:
            number = page.number + 1
            for level, title in headings.get(number, []):
                section = section[:level - 1] + [title]
            blocks = blocks_from(page)
            # Judge the page on its own text only, so a repeated menu cannot hide a scanned page.
            own_text = "\n".join(block["text"] for block in blocks if block["text"] not in boilerplate)
            native.append((page.number, blocks, list(section)))
            if needs_ocr(page, own_text):
                scanned.append(page.number)
        # A text PDF (most pages carry their own text) whose page still "needs OCR" is a photo, cover or
        # chart page, not a scan: OCR it at a lower resolution and send it to the vision model only when
        # OCR finds real but garbled text there, never for a photo.
        born_digital = pdf.page_count >= 5 and pdf.page_count - len(scanned) >= 0.6 * pdf.page_count
        language = doc.claimed.get("language")
        read_by_ocr = ocr_pages(ctx, data, pdf, scanned, language, _ocr.DPI_BORN_DIGITAL if born_digital else _ocr.DPI)
        read, images = [], {}
        for index, blocks, page_section in native:
            method, warnings = "pdf_text", []
            if index in read_by_ocr:
                ocr_blocks, error = read_by_ocr[index]
                ocr_text = ""
                if error:
                    warnings.append(error)
                else:
                    ocr_text = "\n".join(b["text"] for b in ocr_blocks)
                    native_text = "\n".join(block["text"] for block in blocks)
                    if useful_chars(ocr_text) > useful_chars(native_text):
                        blocks, method = ocr_blocks, "ocr"
                        warnings.append("ocr_review")
                    else:
                        warnings.append("ocr_no_improvement")
                if (use_vision and len(images) < vision_budget and (error or method != "ocr" or vision.weak(ocr_text))
                        and not (born_digital and useful_chars(ocr_text) < 80)):
                    images[index] = vision.render(pdf[index])
            read.append((index, blocks, method, warnings, page_section))
        STATS.update(pages=pdf.page_count, ocr_pages=len(scanned), vision_pages=len(images), born_digital=born_digital)
        answers = vision.transcribe(ctx, images, doc.claimed.get("language")) if images else {}
        for index, blocks, method, warnings, page_section in read:
            page = pdf[index]
            width, height = page.rect.width, page.rect.height
            tables, table_warnings = None, []
            answer = answers.get(index)
            if answer is not None:
                vision_blocks, vision_tables = vision.parse(answer, (width, height))
                if vision_blocks or vision_tables:
                    blocks, tables, method = vision_blocks, vision_tables, vision.METHOD
                    warnings = [w for w in warnings if w != "ocr_review"] + [vision.WARNING]
                else:
                    warnings.append("vision_unreadable")
            elif index in images:
                warnings.append("vision_failed")
            text = "\n".join(block["text"] for block in blocks)
            if not any(c.isalnum() for c in text):
                warnings.append("no_readable_text")
            if tables is None:
                if method == "pdf_text" and index in detected:
                    tables, table_warnings = detected[index]  # same blocks, read in a worker
                else:
                    tables, table_warnings = extract_tables(page, blocks, method)
            label_blocks = [] if method == vision.METHOD else blocks   # model text has no positions
            yield {"page": asdict(Page(doc.id, index + 1, printed_label(page, label_blocks, width, height),
                                      text, method != "pdf_text")),
                   "blocks": blocks, "section_path": page_section, "method": method,
                   "lines": list(lines_from(page)) if method == "pdf_text" else [],
                   "warnings": warnings + table_warnings, "tables": tables,
                   "size": (width, height)}


def extract_html(doc, data):
    soup = BeautifulSoup(data, "html.parser")
    for node in soup(["script", "style", "noscript", "nav", "footer"]):
        node.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    section, anchor, blocks, tables = [], None, [], []
    for node in root.find_all(["h1", "h2", "h3", "h4", "p", "li", "table", "figcaption"]):
        if node.find_parent(["table", "li"]) is not None:
            continue
        text = node.get_text(" ", strip=True)
        if node.name in {"h1", "h2", "h3", "h4"}:
            section = section[:int(node.name[1]) - 1] + [text]
            anchor = node.get("id") or (node.parent.get("id") if node.parent else None)
        if node.name == "table":
            rows = [[cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"], recursive=False)]
                    for row in node.find_all("tr")]
            if rows:
                tables.append({"rows": rows, "column_labels": rows[0], "unit": None, "footnotes": [],
                               "bbox": None, "section_path": section, "anchor": anchor})
        elif text:
            blocks.append({"text": text, "section_path": section, "anchor": anchor, "bbox": None})
    text = "\n".join(block["text"] for block in blocks)
    yield {"page": asdict(Page(doc.id, 0, None, text)), "blocks": blocks, "section_path": [],
           "method": "html", "warnings": [] if text or tables else ["no_readable_text"], "tables": tables,
           "size": (0, 0)}


def extract_pages(ctx, doc):
    version = current(ctx, doc)
    data = ctx.objects.get(version["object_key"])
    if version["mime_type"] == "application/pdf":
        yield from extract_pdf(ctx, doc, data)
    else:
        yield from extract_html(doc, data)
