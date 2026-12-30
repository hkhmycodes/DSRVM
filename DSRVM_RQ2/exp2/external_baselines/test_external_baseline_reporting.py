import tempfile
import unittest
from pathlib import Path

from .generate_external_baseline_report import median, percentile, summarize, run_metric, grouped_bar_svg


class ReportingHelpersTest(unittest.TestCase):
    def test_median_and_percentile(self):
        self.assertEqual(median([4, 1, 3, 2]), 2.5)
        self.assertEqual(percentile([4, 1, 3, 2], 95), 4.0)
        self.assertIsNone(median([]))

    def test_summary(self):
        result = summarize([1.0, 2.0, None, 3.0])
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["median"], 2.0)
        self.assertEqual(result["p95"], 3.0)

    def test_post_initial_snapshot_extraction(self):
        row = {"runs": [
            [{"update_to_verdict_ms": None}, {"update_to_verdict_ms": 0.2},
             {"update_to_verdict_ms": 0.4}],
            [{"update_to_verdict_ms": None}, {"update_to_verdict_ms": 0.3}],
        ]}
        self.assertEqual(run_metric(row, "update_to_verdict_ms"), [0.2, 0.4, 0.3])

    def test_svg_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.svg"
            grouped_bar_svg(path, "Title", "Subtitle", ["k=4"],
                            [("engine", [0.25])], "Milliseconds")
            content = path.read_text(encoding="utf-8")
            self.assertIn("<svg", content)
            self.assertIn("Title", content)
            self.assertIn("engine", content)


if __name__ == "__main__":
    unittest.main()
