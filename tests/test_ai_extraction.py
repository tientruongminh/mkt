"""Offline tests for vision reading of scanned pages and AI triage of missed passages (no network)."""
import json
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if "pymupdf" not in sys.modules:
    try:
        import pymupdf  # noqa: F401
    except ImportError:                                     # this test fakes every PDF call
        fake = types.ModuleType("pymupdf")
        fake.table = types.ModuleType("pymupdf.table")
        fake.table.find_tables = lambda page, **options: None
        sys.modules["pymupdf"], sys.modules["pymupdf.table"] = fake, fake.table

from mi.core.models import Chunk, Indicator  # noqa: E402
from mi.extraction import text_extract, vision  # noqa: E402
from mi.mapping import classify, triage  # noqa: E402


class Objects:
    def __init__(self):
        self.data = {}

    def exists(self, key):
        return key in self.data

    def get(self, key):
        return self.data[key]

    def put(self, key, value):
        self.data[key] = value


class Log:
    def __init__(self):
        self.rows = []

    def record(self, *args, **kwargs):
        self.rows.append(args)


class VisionLLM:
    def __init__(self):
        self.calls = 0

    def complete_vision(self, prompt_id, inputs, images, *, contains_internal_data):
        assert contains_internal_data is False and prompt_id == vision.PROMPT and images == [b"png-1"]
        self.calls += 1
        return {"paragraphs": ["Tỷ lệ nợ xấu của FE Credit", "Nợ xấu giảm còn 6,1% cuối quý 3/2026."],
                "tables": [{"title": "Kết quả kinh doanh", "unit": "tỷ đồng",
                            "rows": [["Chỉ tiêu", "9T/2025", "9T/2026"], ["Lợi nhuận", "120", "350"]],
                            "notes": ["Nguồn: báo cáo tài chính"]}], "unreadable": False}


class FakePage:
    def __init__(self, number):
        self.number = number
        self.rect = SimpleNamespace(width=600.0, height=800.0)

    def get_label(self):
        return str(self.number + 1)


class FakePdf:
    def __init__(self, count):
        self.pages = [FakePage(i) for i in range(count)]
        self.page_count = count

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return iter(self.pages)

    def __getitem__(self, index):
        return self.pages[index]

    def get_toc(self):
        return []


class VisionTests(unittest.TestCase):
    def test_weak_text(self):
        self.assertTrue(vision.weak("l1 I| ;; ~~ rn0 2O2b"))
        self.assertTrue(vision.weak(""))
        good = "Lợi nhuận trước thuế của công ty đạt 350 tỷ đồng trong 9 tháng năm 2026, tăng 12% so với cùng kỳ."
        self.assertFalse(vision.weak(good * 2))

    def test_scanned_page_goes_to_vision_and_is_marked(self):
        ctx = SimpleNamespace(settings={"extraction": {"vision": True, "vision_pages_per_document": 4},
                                        "runtime": {"llm_workers": 2}},
                              llm=VisionLLM(), objects=Objects(), dry_run=False)
        doc = SimpleNamespace(id="d1", is_internal=False, how_found="web", value_type=None, source_type=None,
                              claimed={"language": "vi"})
        native = {0: [{"bbox": [0, 0, 1, 1], "text": "Báo cáo thường niên " * 10}], 1: [], 2: []}
        saved = {name: getattr(text_extract, name) for name in
                 ("blocks_from", "needs_ocr", "ocr_page", "repeated_blocks", "native_tables", "_record_date",
                  "lines_from", "extract_tables")}
        saved_render, saved_open = vision.render, text_extract.pymupdf.__dict__.get("open")
        try:
            text_extract.blocks_from = lambda page, textpage=None: (
                [{"bbox": [0, 0, 1, 1], "text": "Doanh thu tăng mạnh nhờ cho vay tiêu dùng " * 4}] if textpage == "tp-3"
                else [{"bbox": [0, 0, 1, 1], "text": "l1 I| ;; rn0"}] if textpage else native[page.number])
            text_extract.needs_ocr = lambda page, text: page.number > 0
            text_extract.ocr_page = lambda ctx, page, language: ("tp-%d" % (page.number + 1), None)
            text_extract.repeated_blocks = lambda pdf: set()
            text_extract.native_tables = lambda ctx, data, count: {}
            text_extract._record_date = lambda ctx, doc, pdf: None
            text_extract.lines_from = lambda page, textpage=None: iter([])
            text_extract.extract_tables = lambda page, blocks, method: ([], [])
            vision.render = lambda page: b"png-%d" % page.number
            text_extract.pymupdf.open = lambda stream, filetype: FakePdf(3)
            pages = list(text_extract.extract_pdf(ctx, doc, b"%PDF-"))
            self.assertEqual([p["method"] for p in pages], ["pdf_text", vision.METHOD, "ocr"])
            scanned = pages[1]
            self.assertIn(vision.WARNING, scanned["warnings"])
            self.assertTrue(scanned["page"]["ocr"])
            self.assertIn("6,1%", scanned["page"]["text"])
            self.assertEqual(scanned["tables"][0]["rows"][1], ["Lợi nhuận", "120", "350"])
            self.assertEqual(scanned["tables"][0]["unit"], "tỷ đồng")
            self.assertEqual(scanned["page"]["printed_label"], "2")
            self.assertEqual(ctx.llm.calls, 1)
            list(text_extract.extract_pdf(ctx, doc, b"%PDF-"))
            self.assertEqual(ctx.llm.calls, 1, "second read comes from the cache")
            doc.is_internal = True
            internal = list(text_extract.extract_pdf(ctx, doc, b"%PDF-"))
            self.assertNotIn(vision.METHOD, [p["method"] for p in internal])
        finally:
            for name, value in saved.items():
                setattr(text_extract, name, value)
            vision.render = saved_render
            if saved_open is None:
                text_extract.pymupdf.__dict__.pop("open", None)
            else:
                text_extract.pymupdf.open = saved_open


    def test_photo_page_in_text_pdf_is_not_sent_to_vision(self):
        """A text PDF's cover or photo page: OCR at the lower resolution, no vision call for a picture."""
        ctx = SimpleNamespace(settings={"extraction": {"vision": True, "vision_pages_per_document": 4},
                                        "runtime": {"llm_workers": 2, "extraction_workers": 1}},
                              llm=VisionLLM(), objects=Objects(), dry_run=False)
        doc = SimpleNamespace(id="d2", is_internal=False, how_found="web", value_type=None, source_type=None,
                              claimed={"language": "vi"})
        saved = {name: getattr(text_extract, name) for name in
                 ("blocks_from", "needs_ocr", "ocr_page", "repeated_blocks", "native_tables", "_record_date",
                  "lines_from", "extract_tables")}
        saved_render, saved_open = vision.render, text_extract.pymupdf.__dict__.get("open")
        dpis = []
        try:
            text_extract.blocks_from = lambda page, textpage=None: (
                [{"bbox": [0, 0, 1, 1], "text": "~ |"}] if textpage
                else [] if page.number == 5 else [{"bbox": [0, 0, 1, 1], "text": "Báo cáo thường niên " * 10}])
            text_extract.needs_ocr = lambda page, text: page.number == 5

            def fake_ocr(ctx, page, language, dpi=None):
                dpis.append(dpi)
                return "tp", None
            text_extract.ocr_page = fake_ocr
            text_extract.repeated_blocks = lambda pdf: set()
            text_extract.native_tables = lambda ctx, data, count: {}
            text_extract._record_date = lambda ctx, doc, pdf: None
            text_extract.lines_from = lambda page, textpage=None: iter([])
            text_extract.extract_tables = lambda page, blocks, method: ([], [])
            vision.render = lambda page: b"png-%d" % page.number
            text_extract.pymupdf.open = lambda stream, filetype: FakePdf(6)
            pages = list(text_extract.extract_pdf(ctx, doc, b"%PDF-"))
            self.assertEqual(len(pages), 6)
            self.assertEqual(ctx.llm.calls, 0, "a photo page in a text PDF never goes to the vision model")
            self.assertEqual(dpis, [150])
            self.assertEqual(text_extract.STATS["ocr_pages"], 1)
            self.assertTrue(text_extract.STATS["born_digital"])
        finally:
            for name, value in saved.items():
                setattr(text_extract, name, value)
            vision.render = saved_render
            if saved_open is None:
                text_extract.pymupdf.__dict__.pop("open", None)
            else:
                text_extract.pymupdf.open = saved_open

class TriageLLM:
    def __init__(self):
        self.calls = []

    def complete(self, prompt_id, inputs, *, contains_internal_data):
        self.calls.append(inputs)
        matches = []
        for row in inputs["passages"]:
            if "quá hạn" in row["text"]:
                matches.append({"passage": row["passage"], "indicators": ["npl_ratio", "made_up"]})
        matches.append({"passage": "p99", "indicators": ["npl_ratio"]})
        return {"matches": matches}


def _chunk(cid, text, entity=None, warnings=()):
    return Chunk(cid, "d1", 1, [], "paragraph", text, "vi", entity, warnings=list(warnings))


class TriageTests(unittest.TestCase):
    def setUp(self):
        npl = Indicator("npl_ratio", "risk", "NPL ratio", "Tỷ lệ nợ xấu", "%", "ratio", synonyms_vi=["nợ xấu"])
        entity = SimpleNamespace(id="fe", name="FE Credit", aliases=["FE Credit", "FECredit"])
        self.ctx = SimpleNamespace(
            settings={"mapping": {"ai_triage_chunks": 10}, "runtime": {"llm_workers": 2}},
            reference=SimpleNamespace(indicators={"npl_ratio": npl}, entities={"fe": entity},
                                      dictionary_version="t1"),
            llm=TriageLLM(), objects=Objects(), log=Log(), dry_run=False)
        self.doc = SimpleNamespace(id="d1", entity_ids=["fe"], is_internal=False)

    def test_missed_wording_is_recovered(self):
        chunks = [_chunk("c1", "Tỷ lệ nợ xấu của FE Credit là 6,1%."),
                  _chunk("c2", "Dư nợ quá hạn trên 90 ngày chiếm 5,8% tổng dư nợ."),
                  _chunk("c3", "Công ty khai trương 12 điểm giới thiệu dịch vụ mới."),
                  _chunk("c4", "Tỷ lệ quá hạn đọc từ ảnh 6%", warnings=["vision_transcription"])]
        selected = [chunks[0]]
        import mi.mapping.prefilter as prefilter
        saved = prefilter.match
        prefilter.match = triage.match = lambda ctx, chunk: (
            [], ["npl_ratio"] if "nợ xấu" in chunk.text.lower() else [])
        classify.match = prefilter.match
        try:
            hints = triage.triage(self.ctx, self.doc, chunks, selected)
            self.assertEqual(hints, {"c2": ["npl_ratio"]})
            sent = [row["text"] for call in self.ctx.llm.calls for row in call["passages"]]
            self.assertNotIn(chunks[0].text, sent)
            self.assertFalse(any("ảnh" in text for text in sent), "vision pages are not sent again")
            classified = classify.classify(self.ctx, [chunks[1]], indicator_hint_for=hints)
            self.assertEqual(list(classified[0]["indicators"]), ["npl_ratio"])
            again = triage.triage(self.ctx, self.doc, chunks, selected)
            self.assertEqual(again, hints)
            self.assertEqual(len(self.ctx.llm.calls), 1, "answers are cached")
            self.ctx.settings["mapping"]["ai_triage_chunks"] = 0
            self.assertEqual(triage.triage(self.ctx, self.doc, chunks, selected), {})
        finally:
            prefilter.match = triage.match = classify.match = saved


if __name__ == "__main__":
    unittest.main()


class VisionRequestTests(unittest.TestCase):
    def test_openai_body_carries_the_image(self):
        import os
        from mi.core.llm import DataPolicyError, LLMClient
        client = LLMClient({"llm": {"provider": "openai", "base_url": "https://gateway.example/v1", "model": "m1"}})
        sent = {}

        def fake(task, url, body, headers, timeout=60):
            sent.update(task=task, url=url, body=body)
            return {"choices": [{"finish_reason": "stop", "message": {"content": '{"paragraphs": ["a"], "tables": []}'}}]}
        client._timed = fake
        saved = dict(os.environ)
        os.environ.update(OPENAI_API_KEY="test-key", MI_VISION_MODEL="vision-1")
        os.environ.pop("OPENAI_BASE_URL", None)
        os.environ.pop("OPENAI_MODEL", None)
        try:
            answer = client.complete_vision("p.v1", {"instructions": "x"}, [b"\x89PNG"], contains_internal_data=False)
            with self.assertRaises(DataPolicyError):
                client.complete_vision("p.v1", {}, [b"x"], contains_internal_data=True)
        finally:
            os.environ.clear()
            os.environ.update(saved)
        self.assertEqual(answer["paragraphs"], ["a"])
        self.assertEqual(sent["body"]["model"], "vision-1")
        parts = sent["body"]["messages"][1]["content"]
        self.assertEqual(parts[0]["type"], "text")
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/png;base64,iVBORw"))
