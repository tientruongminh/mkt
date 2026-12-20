"""Produce version-linked, page-located chunks for the evidence consumer."""

from dataclasses import asdict
import re

from mi.core.models import Chunk
from mi.core.status import EntityRole
from mi.reference.entities import entity_pattern, folded, mention_matches

_NOTE = re.compile(r"^(?:Nguồn|Chú thích|Source|Notes?)\s*:", re.I)
_AXIS = re.compile(r"^(?:20\d{2}|Q[1-4]-\d{2}|[1-4]Q-\d{2})$", re.I)
_QUARTER = re.compile(r"(?:Q([1-4])[- /]*(20)?(\d{2})|([1-4])Q[- /]*(20)?(\d{2}))\b", re.I)
_CHART_TITLE = re.compile(r"NPL|\bCIR\b|\bNIM\b|loan balance|dư nợ|credit to customers", re.I)


def flatten(text):
    return re.sub(r"\s+", " ", text).strip()


def entity_catalog(ctx):
    return {
        entity.id: entity_pattern(entity)
        for entity in ctx.reference.entities.values()
        if entity.role != EntityRole.SECTOR
    }


def resolve_subject(text, heading, catalog, publisher_id):
    text = folded(text)
    matches = mention_matches(text, catalog)
    subjects = set(matches)
    if len(subjects) == 1:
        return subjects.pop()
    if publisher_id in subjects and re.search(
            r"bank.{0,10}consolidated|consolidated (?:credit|profit)|parent bank", text, re.I):
        return publisher_id
    subsidiaries = subjects - {publisher_id}
    if len(subsidiaries) == 1 and publisher_id in subjects:
        key = next(iter(subsidiaries))
        match = matches[key]
        before, after = text[:match.start()], text[match.end():]
        if re.search(r"(?:\bof|segment,)\s*$", before, re.I) or re.match(
                r"\s+(?:delivered|reported|maintained|recorded|surpassed|reached)\b", after, re.I):
            return key
    if not subjects:
        subjects = set(mention_matches(folded(heading), catalog))
        if len(subjects) == 1:
            return subjects.pop()
    return None


def scope(text, subject, publisher, catalog):
    if not subject:
        return None
    if re.search(r"consolidated|hợp nhất", text, re.I) and subject == publisher:
        return "consolidated"
    if re.search(r"parent bank|ngân hàng mẹ", text, re.I) and subject == publisher:
        return "bank_only"
    loan_subject = re.search(r"(?:credit to customers of|dư nợ khách hàng của)\s+([^,.;]+)", text, re.I)
    if subject != publisher and loan_subject and catalog[subject].match(folded(loan_subject[1])):
        return "standalone"
    return None


def quarters(text):
    return {(a or d, c or f) for a, _, c, d, _, f in _QUARTER.findall(text)}


def chart_regions(page, notes):
    lines = page.get("lines", [])
    width, height = page["size"]
    candidates = [line for line in lines if _CHART_TITLE.search(line["text"])
                  and 5 < len(line["text"]) < 85 and line["bbox"][1] > height * .17]
    for title in candidates:
        box = title["bbox"]
        half = width / 2
        # Slide panels have separate headings and axes on each side of the gutter.
        left, right = (0, half) if box[0] < half else (half, width)
        bottom = min((other["bbox"][1] for other in lines
                      if other["bbox"][1] > box[3] + height * .10
                      and left <= other["bbox"][0] < right
                      and (other["size"] >= title["size"] - .2 or _NOTE.match(other["text"]))),
                     default=height * .94)
        region = [line for line in lines if left <= line["bbox"][0] < right and
                  box[3] <= line["bbox"][1] < bottom]
        axis = sorted((line for line in region if _AXIS.fullmatch(line["text"])),
                      key=lambda line: line["bbox"][0])
        if len(axis) < 3:
            continue
        periods = [line["text"] for line in axis]
        unit_labels = [line["text"] for line in region if "đơn vị" in line["text"].lower()
                       or re.match(r"VND\s", line["text"], re.I)]
        labels = [line["text"] for line in region if line["text"] in {"NPL", "CIR", "NIM"}]
        values = [line for line in region if re.fullmatch(r"[<>≈]?\s*\d[\d.,]*%?", line["text"])
                  and not _AXIS.fullmatch(line["text"])]
        position = lambda line: (line["bbox"][0] + line["bbox"][2]) / 2
        series = []
        if len(labels) == 1 and len({v["text"] for v in axis}) == len(axis):
            percents = [line for line in values if line["text"].endswith("%")]
            assignments = {}
            for value in percents:
                nearest = min(axis, key=lambda line: abs(position(value) - position(line)))
                assignments.setdefault(nearest["text"], []).append(value["text"])
            if len(assignments) == len(axis) and all(len(v) == 1 for v in assignments.values()):
                series.append({"row_label": labels[0], "unit": "%",
                               "values": {period: assignments[period][0] for period in periods}})
        warning = []
        for note in notes:
            cited = quarters(note)
            if cited and quarters(" ".join(periods)) and cited.isdisjoint(quarters(" ".join(periods))):
                warning.append("chart_footnote_period_conflict")
        yield {
            "title": title["text"],
            "text": "\n".join([title["text"], *(line["text"] for line in region), *notes]),
            "bbox": [left, box[1], right, bottom],
            "column_labels": periods,
            "row_labels": labels,
            "period_labels": periods,
            "unit": unit_labels or None,
            "footnotes": notes,
            "series": series,
            "warnings": warning,
        }


def chunk(ctx, doc, version_id, extracted, catalog, publisher_id):
    page = extracted["page"]
    blocks = extracted["blocks"]
    midpoint = extracted["size"][0] / 2
    lines = extracted.get("lines", [])
    headings = [line for line in lines if line["bbox"][1] < extracted["size"][1] * .27
                and len(line["text"]) < 145
                and resolve_subject(line["text"], "", catalog, publisher_id)
                not in {None, publisher_id}]
    section_titles = [line for line in lines if line["text"].isupper()]
    notes = [block["text"] for block in blocks if _NOTE.match(block["text"])]
    evidence = []

    def append(kind, text, detail):
        section = detail.get("section_path", extracted["section_path"])
        box = detail.get("bbox")
        if "section_path" not in detail and box:
            center = (box[0] + box[2]) / 2

            def covers_column(line):
                left, _, right, _ = line["bbox"]
                return left < midpoint < right or (
                    not box[0] < midpoint < box[2]
                    and (left + right < 2 * midpoint) == (center < midpoint)
                )

            # A heading applies below itself in its column, up to the next section title.
            heading = next((line for line in headings if covers_column(line) and line["bbox"][1] <= box[1]
                            and not any(line["bbox"][1] < title["bbox"][1] <= box[1]
                                        and title["size"] > line["size"] and covers_column(title)
                                        for title in section_titles)), None)
            if heading:
                section = [*section, heading["text"]]
        subject = resolve_subject(text, " ".join(section), catalog, publisher_id)
        # Scope terms stay attached to the matching paragraph, table, or chart only.
        item = asdict(Chunk(f"{version_id}:p{page['page_no']}:{len(evidence) + 1}",
                            doc.id, page["page_no"], section, kind, text,
                            doc.language or doc.claimed.get("language"), subject))
        item.update(detail)
        item.update(file_version_id=version_id, printed_label=page["printed_label"],
                    extraction_method=extracted["method"],
                    entity_scope=scope(text, subject, publisher_id, catalog), is_internal=doc.is_internal,
                    row_label=" | ".join(str(v) for v in detail.get("row_labels", []) if v) or None,
                    column_label=" | ".join(str(v) for v in detail.get("column_labels", []) if v) or None,
                    period_label=" | ".join(detail.get("period_labels", [])) or None,
                    unit_label=" | ".join(detail["unit"]) if isinstance(detail.get("unit"), list)
                    else detail.get("unit"),
                    footnote="\n".join(detail.get("footnotes", [])) or None,
                    web_anchor=detail.get("anchor"),
                    warnings=list(dict.fromkeys(extracted["warnings"] + detail.get("warnings", []))))
        if extracted["method"] == "html":
            item["page_no"] = None
        evidence.append(item)

    for block in blocks:
        text = block["text"]
        kind = "note" if _NOTE.match(text) else "paragraph"
        # A subsidiary results paragraph can switch legal entity mid-block.
        segments = re.split(r"(?<=\.)\s+(?=In the securities sector|Notably,\s+the parent bank)",
                            flatten(text)) if kind == "paragraph" else [text]
        for segment in segments:
            append(kind, segment, {key: value for key, value in block.items() if key != "text"})
    for table in extracted["tables"]:
        columns = table["column_labels"]
        combined = {**table, "row_labels": [row[0] for row in table["rows"] if row],
                    "period_labels": list(dict.fromkeys(re.findall(r"\b20\d{2}\b", str(columns))))}
        append("table", "\n".join(" | ".join("" if cell is None else str(cell) for cell in row)
                                   for row in table["rows"]), combined)
    for chart in chart_regions(extracted, notes):
        append("chart", chart.pop("text"), chart)
    return evidence
