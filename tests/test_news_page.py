"""Press headlines and News page filters (python -m unittest tests.test_news_page)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mi.report.pack import press_title  # noqa: E402


class PressTitleTest(unittest.TestCase):
    def test_site_and_section_tails_go(self):
        self.assertEqual(press_title("Mcredit: lãi giảm - Tài chính - Vietnambiz.vn", "VietnamBiz"), "Mcredit: lãi giảm")
        self.assertEqual(press_title("Nợ xấu tăng | CafeF", "CafeF"), "Nợ xấu tăng")
        self.assertEqual(press_title("[Video] HD SAISON ra mắt thẻ", "VnExpress"), "HD SAISON ra mắt thẻ")

    def test_real_dashes_stay(self):
        self.assertEqual(press_title("Home Credit - Vay tiêu dùng", "Tuổi Trẻ"), "Home Credit - Vay tiêu dùng")
        self.assertEqual(press_title("Lãi suất giảm - nhưng nợ xấu tăng mạnh", "Tuổi Trẻ"),
                         "Lãi suất giảm - nhưng nợ xấu tăng mạnh")

    def test_shouting_capitals_keep_brands(self):
        self.assertEqual(press_title("FE CREDIT CHẠY CHIẾN DỊCH TẾT QUA 50 ĐẠI LÝ", "24h", ("FE CREDIT",)),
                         "FE CREDIT chạy chiến dịch tết qua 50 đại lý")
        self.assertEqual(press_title("NHNN SIẾT CHO VAY TIÊU DÙNG - Báo Thanh Niên", "Thanh Niên"),
                         "NHNN siết cho vay tiêu dùng")


if __name__ == "__main__":
    unittest.main()
