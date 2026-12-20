"""The local server runs the report writer, serves web-v2 at /v2/ and the checklist at /api/progress."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(Path(__file__).parent / "fixtures"))

import make_run  # noqa: E402
import server  # noqa: E402

RUN_ID = "a" * 32


class ServerV2(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.saved = (server.DATA, server.REPORTS, server.LOGS, dict(os.environ))
        server.DATA, server.REPORTS, server.LOGS = self.tmp, self.tmp / "reports", self.tmp / "logs"
        server.LOGS.mkdir()
        make_run.main(self.tmp / "runs" / RUN_ID)
        os.environ.update(MI_REPORT_AI="0")

    def tearDown(self):
        server.DATA, server.REPORTS, server.LOGS, environ = self.saved
        os.environ.clear()
        os.environ.update(environ)
        server.LAYOUT["current"] = None

    def get(self, port, path):
        with urlopen(f"http://127.0.0.1:{port}{path}") as response:
            return response.status, response.read()

    def test_report_step_and_pages(self):
        from backend.runlog import RunLayout
        lines = []
        layout = RunLayout(RUN_ID, lines.append, on_change=lambda p: server.save_progress(RUN_ID, p))
        server.LAYOUT["current"] = layout
        layout.feed("  demo        START    run=x mode=auto_collect")
        layout.feed("  ui-export   START    Building")
        self.assertEqual(server.write_report(RUN_ID, layout.feed), "written")
        layout.feed("  demo        DONE     utc=now")
        index = json.loads((server.REPORTS / "index.json").read_text(encoding="utf-8"))
        self.assertTrue(index["reports"])
        steps = {row["title"]: row for row in layout.progress()["steps"]}
        self.assertEqual(steps["AI VIẾT BÁO CÁO & QUIZ"]["status"], "done")
        self.assertIn("stories", steps["AI VIẾT BÁO CÁO & QUIZ"]["note"])
        self.assertTrue((server.LOGS / f"{RUN_ID}.progress.json").is_file())

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.DemoHandler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            port = httpd.server_port
            self.assertEqual(self.get(port, "/v2/index.html")[0], 200)
            self.assertEqual(self.get(port, "/v2/assets/app.js")[0], 200)
            served = json.loads(self.get(port, "/v2/reports/index.json")[1])
            # Local reports first, then the reports shipped with the site that they do not replace (the baseline).
            self.assertEqual(served["reports"][:len(index["reports"])], index["reports"])
            self.assertIn("nen-2026-12", [row["id"] for row in served["reports"]])
            entry = served["reports"][0]["id"]
            self.assertIn("stories", json.loads(self.get(port, f"/v2/reports/{entry}/report.json")[1]))
            progress = json.loads(self.get(port, "/api/progress")[1])
            self.assertEqual(progress["status"], "completed")
            server.LAYOUT["current"] = None
            saved = json.loads(self.get(port, f"/api/progress?run={RUN_ID}")[1])
            self.assertEqual(saved["id"], RUN_ID)
            with self.assertRaises(Exception):
                self.get(port, "/v2/../server.py")
        finally:
            httpd.shutdown()


if __name__ == "__main__":
    unittest.main()
