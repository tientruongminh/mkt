"""Offline tests for the report writer (no network, no API key): python -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests" / "fixtures"))

import make_run  # noqa: E402
from mi.report import __main__ as cli  # noqa: E402
from mi.report.check import Support, calc_results, numbers_in  # noqa: E402


def _n(inputs, title_part):
    """Source number of the first fact line mentioning title_part."""
    for line in inputs["facts"].splitlines():
        if title_part in line:
            return int(line.split("[")[1].split("]")[0])
    raise AssertionError(title_part)


class FakeClient:
    """Answers like the hosted model would, including two mistakes the checks must catch."""

    def __init__(self):
        self.tasks = []

    def complete(self, prompt_id, inputs, *, contains_internal_data):
        assert contains_internal_data is False
        task = prompt_id.rsplit(".", 1)[-1]
        self.tasks.append(task)
        if task == "analyst":
            if inputs["company"] != "FE CREDIT":
                return {"trend": "● giữ nguyên", "thesis": "Giữ nguyên vị thế", "findings": []}
            n = _n(inputs, "kế hoạch")
            return {"trend": "▼ yếu đi", "thesis": "Phòng thủ, làm sạch nợ",
                    "findings": [{
                        "kit": "performance", "importance": 5, "status": "Mới",
                        "title": "FE còn thiếu 868 tỷ so với kế hoạch lợi nhuận 2026",
                        "stat": "868 tỷ", "stat_label": "lợi nhuận còn thiếu so với kế hoạch 2026",
                        "context": [f"Kế hoạch lợi nhuận trước thuế 2026 của FE là 1.179 tỷ [{n}]",
                                    f"Nguồn tuần này không nêu lý do điều chỉnh [{n}]"],             # absence: must go
                        "what": [f"LNTT 9T/2026 đạt 311 tỷ, bằng 26% kế hoạch 1.179 tỷ [{n}]",
                                 f"FE còn thiếu 868 tỷ so với kế hoạch lợi nhuận 2026 [{n}]",    # repeats the title: must go
                                 f"FE giảm lãi suất trả góp xuống 9.999 đồng [{n}]",          # invented: must go
                                 "Không có nguồn cho câu này"],                                 # uncited: must go
                        "calc": "1.179 − 311 = 868 tỷ; 311 ÷ 1.179 = 26%",
                        "progress": 26, "target": 75,
                        "sowhat": [{"text": "Áp lực Q4 có thể đẩy FE nới điều kiện tại đại lý", "inference": True},
                                   {"text": "Thị phần FE giảm 4,2 điểm", "inference": False}],      # unsupported fact
                        "todo": [{"owner": "Kinh doanh", "task": "Khảo sát 10 đại lý xe máy của FE", "due": "08/01/2027"}],
                        "bottom_line": "Giữ giá Tết, theo dõi điểm bán", "change": ["FE giảm lãi suất thật tại đại lý"],
                        "confidence": 3, "confidence_note": "Số từ báo cáo ngân hàng mẹ", "facts": ["F1"]}],
                    "profile": {"owner": "VPBank 50%, SMBCCF 49%", "business": "Cho vay tiêu dùng lớn nhất nhóm",
                                "metrics": [["LNTT 9T/2026", f"311 tỷ [{n}]"]], "strengths": [{"text": "Quy mô", "inference": False}],
                                "weaknesses": [], "strategy": [], "moat": "Quy mô (mạnh)"},
                    "synthesis": {"durable": "Quy mô", "vulnerable": "Nợ xấu", "trajectory": "Phòng thủ"},
                    "signposts": [{"signal": "FE giảm lãi suất tại đại lý", "then": "Xem lại giá"}],
                    "calendar": [["28/02/2027", f"Hết chiến dịch Tết của FE [{n}]"]], "need_more": ["Số FE 9T/2026 chi tiết"]}
        if task == "editor":
            k = next(int(line.split("[")[1].split("]")[0]) for line in inputs["news"].splitlines() if "14,9%" in line)
            return {"title": "Cạnh tranh tài chính tiêu dùng tuần 52", "headline": "FE còn thiếu 868 tỷ so với kế hoạch",
                    "summary": [{"claim": "FE còn thiếu 868 tỷ", "rest": "Giữ giá Tết", "owner": "Kinh doanh"}],
                    "decisions": [{"owner": "Kinh doanh", "due": "trước 08/01/2027", "question": "Giữ hay giảm lãi suất Tết?",
                                   "advice": "Giữ, trừ khi FE giảm thật"}],
                    "stories": ["fe.0", "nonexistent.3"],
                    "overview": {"headline": "Nợ xấu ngành tăng nhanh hơn dư nợ",
                                 "kpis": [{"v": "14,9%", "l": "nợ xấu ngành tăng 6T/2026", "src": f"[{k}]"},
                                          {"v": "77,7%", "l": "con số bịa", "src": f"[{k}]"}], "trends": []},
                    "theses": [{"company": "FE CREDIT", "trend": "▼ yếu đi", "text": "Phòng thủ"}],
                    "short_news": [{"text": "NHNN đề xuất trần 400 triệu", "src": "[99]"}],
                    "news_story": [{"n": 1, "story": 0}], "calendar": [], "need_more": []}
        if task == "critic":
            return {"issues": [{"path": "stories[0].bottom_line", "problem": "mơ hồ",
                                "fix": "Giữ giá Tết; khảo sát 10 đại lý trước 08/01/2027", "make_inference": False}],
                    "verdict": "Ổn"}
        if task == "quiz":
            n = int(inputs["stories"][0]["what"][0].split("[")[1].split("]")[0])
            return {"quiz": [{"kind": "Số 1 · FE CREDIT", "text": "FE đạt bao nhiêu % kế hoạch lợi nhuận sau 9 tháng?",
                              "min": 0, "max": 100, "step": 1, "unit": "%", "answer": 26, "why": "311/1.179", "src": f"[{n}]", "story": 0},
                             {"kind": "Số 2", "text": "Câu bịa", "min": 0, "max": 100, "step": 1, "unit": "%", "answer": 63,
                              "why": "", "src": f"[{n}]", "story": 0}],
                    "flashcards": [{"q": "FE còn thiếu bao nhiêu so với kế hoạch?", "a": "868 tỷ", "note": "", "src": f"[{n}]", "story": 0},
                                   {"q": "Thẻ bịa", "a": "4.321 tỷ", "note": "", "src": f"[{n}]", "story": 0}]}
        raise AssertionError(task)


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        make_run.main(self.tmp / "run")

    def run_cli(self, client=None, period="2026-W52"):
        args = ["--run-dir", str(self.tmp / "run"), "--out", str(self.tmp / "reports"), "--period", period,
                "--today", "2026-12-28", "--cache-dir", str(self.tmp / "cache")]
        if client is None:
            args.append("--no-ai")
            cli.main(args)
        else:
            from mi.report import writer
            original = writer.Model.__init__

            def init(model, _client, cache_dir, workers=4, log=print):
                original(model, client, cache_dir, workers, log)
            writer.Model.__init__ = init
            try:
                import mi.core.llm
                saved = mi.core.llm.LLMClient
                mi.core.llm.LLMClient = lambda settings: client
                cli.main(args)
            finally:
                writer.Model.__init__ = original
                mi.core.llm.LLMClient = saved
        report = json.loads((self.tmp / "reports" / period / "report.json").read_text(encoding="utf-8"))
        audit = json.loads((self.tmp / "reports" / period / "audit.json").read_text(encoding="utf-8"))
        return report, audit

    def test_numbers(self):
        self.assertEqual([t for t, _ in numbers_in("LNTT 9T/2026 311 tỷ, 26% [1], ngày 01/12/2026, 3 việc")], ["311", "26"])
        self.assertEqual(calc_results("1.179 − 311 = 868 tỷ; 311 ÷ 1.179 = 26%"), ([868.0, 26.0], []))
        self.assertEqual(calc_results("1.179 − 311 = 900")[0], [])
        self.assertEqual(Support("kế hoạch 1.179 tỷ").unsupported("1.179 và 868", [868]), [])

    def test_data_only_report_renders_every_section(self):
        report, _ = self.run_cli()
        for key in ("summary", "stories", "scorecard", "news", "quiz", "flashcards", "overview", "landscape",
                    "comparison", "benchmark", "synthesis", "method", "sources"):
            self.assertIn(key, report)
        self.assertTrue(report["stories"])
        self.assertFalse(report["generated"]["by_model"])
        self.assertTrue(all(story["company"] != "Home Credit Vietnam" for story in report["stories"]))
        index = json.loads((self.tmp / "reports" / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(index["reports"][0]["id"], "2026-W52")

    def test_agent_report_is_checked(self):
        client = FakeClient()
        report, audit = self.run_cli(client)
        self.assertEqual(sorted(set(client.tasks)), ["analyst", "critic", "editor", "quiz"])
        story = report["stories"][0]
        self.assertTrue(report["generated"]["by_model"])
        self.assertEqual(len(story["what"]), 1, story["what"])                      # invented and uncited removed
        self.assertIn("1.179", story["what"][0])
        self.assertEqual(len(story["context"]), 1, story["context"])                # "source does not say" removed
        self.assertEqual(story["stat"], "868 tỷ")                                    # supported by the calculation
        self.assertTrue(story["sowhat"][1]["inference"])                            # unsupported fact relabelled
        self.assertIn("khảo sát 10 đại lý", story["bottom_line"])                   # critic fix applied
        self.assertEqual([k["v"] for k in report["overview"]["kpis"]], ["14,9%"])   # invented KPI removed
        self.assertEqual(report["short_news"][0]["src"], "")                        # unknown source dropped
        self.assertEqual([q["answer"] for q in report["quiz"]], [26])
        self.assertEqual([c["a"] for c in report["flashcards"]], ["868 tỷ"])
        actions = {event["action"] for event in audit["events"]}
        self.assertTrue({"removed_unsupported_number", "removed_uncited", "relabelled_inference", "critic_fixed",
                         "removed_absence", "removed_repeat_of_title"} <= actions)
        quality = report["quality"]                                                    # rubric self-grade
        self.assertEqual(quality["stories"][0]["scores"]["moi"], 2)                  # calculation the press did not make
        self.assertEqual(quality["stories"][0]["scores"]["nen_lam"], 2)              # named owner and date
        self.assertEqual(quality["stories"][0]["scores"]["chinh_xac"], 2)            # every number found again
        # a second run reuses the cached answers: no new model calls
        again = FakeClient()
        self.run_cli(again)
        self.assertEqual(again.tasks, [])

    def test_followup_report_keeps_numbers_and_reviews(self):
        self.run_cli(FakeClient())
        report, _ = self.run_cli(FakeClient(), period="2027-W01")
        self.assertEqual(report["number"], 2)
        self.assertTrue(any(item.get("review") for item in report["quiz"]))

    def test_baseline_is_read_as_history_without_its_refs(self):
        from datetime import date
        from mi.report.pack import Pack, load_prior
        from mi.report.periods import parse
        own, shipped = self.tmp / "own", self.tmp / "shipped"
        for folder, rid, published in ((own, "2026-W50", "14/12/2026"), (shipped, "nen-2026-12", "21/12/2026"),
                                       (shipped, "2026-W50", "01/01/2000")):
            (folder / rid).mkdir(parents=True, exist_ok=True)
            (folder / rid / "report.json").write_text(json.dumps({"id": rid, "published": published, "headline": rid,
                "theses": [{"company": "FE CREDIT", "trend": "▼ yếu đi", "text": "FE thiếu 868 tỷ so với kế hoạch [17]"}]},
                ensure_ascii=False), encoding="utf-8")
            listed = json.loads((folder / "index.json").read_text(encoding="utf-8"))["reports"] if (folder / "index.json").is_file() else []
            (folder / "index.json").write_text(json.dumps({"reports": listed + [{"id": rid}]}), encoding="utf-8")
        prior = load_prior([own, shipped], before="2026-W51")
        self.assertEqual([row["id"] for row in prior], ["nen-2026-12", "2026-W50"])   # newest first, own copy wins
        self.assertEqual(prior[1]["published"], "14/12/2026")
        pack = Pack(period=parse("2026-W51"), companies=[], sources=[], facts=[], series={}, news=[], prior=prior)
        lines = pack.prior_lines()
        self.assertIn("868 tỷ", lines)
        self.assertNotIn("[17]", lines)                                              # old source numbers removed

    def test_rubric_flags_fluff_old_news_and_unverified_numbers(self):
        from mi.report.pack import Pack
        from mi.report.periods import parse
        from mi.report.score import score_report
        pack = Pack(period=parse("2026-W51"), companies=[], facts=[], series={}, news=[],
                    sources=[{"n": 1, "title": "HC vào top 100 doanh nghiệp bền vững", "date": "01/03/2026", "read": "",
                              "use": "", "text": "Top 100"},
                             {"n": 2, "title": "FE lãi 611 tỷ năm 2025", "date": "20/01/2026", "text": "lãi 611 tỷ"}])
        pack.source_text = lambda numbers: " ".join(s.get("text", "") for s in pack.sources if s["n"] in numbers)
        kit = {"owners": ["Kinh doanh"]}
        fluff = {"title": "Home Credit vào top 100 doanh nghiệp bền vững", "status": "Mới", "what": ["Top 100 [1]"],
                 "sowhat": [], "todo": [], "stat": ""}
        old = {"title": "FE lãi 611 tỷ", "status": "Mới", "what": ["FE lãi 611 tỷ năm 2025 [2]", "FE lãi 700 tỷ [2]"],
               "sowhat": [{"text": "Cần theo dõi", "inference": True}],
               "todo": [{"owner": "Kinh doanh", "task": "So sánh biên lợi nhuận với Home Credit", "due": "31/01/2027"}], "stat": "611 tỷ"}
        quality = score_report(pack, [fluff, old], kit)
        first, second = quality["stories"]
        self.assertEqual(first["scores"]["chon_loc"], 0)                              # award/ESG piece
        self.assertEqual(second["scores"]["chon_loc"], 0)                             # "Mới" on old evidence only
        self.assertEqual(second["scores"]["chinh_xac"], 0)                            # 700 is not in the source
        self.assertEqual(second["scores"]["vay_thi_sao"], 0)                          # generic "cần theo dõi"
        self.assertEqual(second["scores"]["nen_lam"], 2)
        self.assertFalse(quality["pass"])

    def test_critic_cannot_delete_proposed_dates(self):
        from mi.report.check import Audit
        from mi.report.writer import apply_critic
        report = {"stories": [{"todo": [{"owner": "Rủi ro", "task": "Lập bảng nợ xấu theo kỳ", "due": "31/03/2027"}]}]}
        audit = Audit()
        apply_critic(report, {"issues": [{"path": "stories[0].todo[0].due", "problem": "Hạn không có căn cứ", "fix": ""}]}, audit)
        self.assertEqual(report["stories"][0]["todo"][0]["due"], "31/03/2027")
        self.assertEqual(audit.count("critic_ignored"), 1)


if __name__ == "__main__":
    unittest.main()
