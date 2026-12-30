#!/usr/bin/env python3
"""Regression tests for strict Tulkun v4 ingress-snapshot parsing."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
EXP2 = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(EXP2))

from run_external_baselines import (
    parse_tulkun_final_snapshot_pairs,
    parse_tulkun_snapshot_result_lines,
)

BEGIN = "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_BEGIN"
END = "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_END"
COUNT = "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT=2"
EXPECTED = {"edge-a->edge-b", "edge-b->edge-a"}


def result(source: str, destination: str, verdict: bool) -> str:
    value = "true" if verdict else "false"
    return (
        f"invariants: (exists >= 1, {source}.*{destination}) , "
        f"result: {value}"
    )


def live_output(rows: list[str], count_line: str = COUNT) -> str:
    return "\n".join(["initialization output", BEGIN, count_line, *rows, END,
                      "verification time: [1], avg: 0.001ms"])


class TulkunSnapshotParserTests(unittest.TestCase):
    def test_accepts_exact_ingress_snapshot(self):
        output = live_output([
            result("edge-a", "edge-b", True),
            result("edge-b", "edge-a", False),
        ])
        observed = parse_tulkun_final_snapshot_pairs(output, EXPECTED, 2)
        self.assertEqual(observed, {
            "edge-a->edge-b": True,
            "edge-b->edge-a": False,
        })

    def test_rejects_duplicate_pair_even_when_both_values_match(self):
        output = live_output([
            result("edge-a", "edge-b", True),
            result("edge-a", "edge-b", True),
            result("edge-b", "edge-a", False),
        ])
        with self.assertRaisesRegex(ValueError, "duplicate endpoint pair"):
            parse_tulkun_final_snapshot_pairs(output, EXPECTED, 2)

    def test_rejects_missing_pair(self):
        output = live_output([result("edge-a", "edge-b", True)])
        with self.assertRaisesRegex(ValueError, "missing endpoint pairs"):
            parse_tulkun_final_snapshot_pairs(output, EXPECTED, 2)

    def test_rejects_unknown_pair(self):
        output = live_output([
            result("edge-a", "edge-c", True),
            result("edge-b", "edge-a", False),
        ])
        with self.assertRaisesRegex(ValueError, "unexpected endpoint pair"):
            parse_tulkun_final_snapshot_pairs(output, EXPECTED, 2)

    def test_rejects_wrong_ingress_count(self):
        output = live_output([
            result("edge-a", "edge-b", True),
            result("edge-b", "edge-a", False),
        ], "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT=3")
        with self.assertRaisesRegex(ValueError, "ingress count 3"):
            parse_tulkun_final_snapshot_pairs(output, EXPECTED, 2)

    def test_rejects_missing_or_duplicate_ingress_count(self):
        rows = [
            result("edge-a", "edge-b", True),
            result("edge-b", "edge-a", False),
        ]
        with self.assertRaisesRegex(ValueError, "ingress-count marker"):
            parse_tulkun_final_snapshot_pairs(
                live_output(rows, "NO_INGRESS_COUNT"), EXPECTED, 2
            )
        with self.assertRaisesRegex(ValueError, "ingress-count marker"):
            parse_tulkun_final_snapshot_pairs(
                live_output(rows, COUNT + "\\n" + COUNT), EXPECTED, 2
            )

    def test_rejects_missing_or_reordered_snapshot_markers(self):
        good_rows = [
            result("edge-a", "edge-b", True),
            result("edge-b", "edge-a", False),
        ]
        with self.assertRaisesRegex(ValueError, "exactly one"):
            parse_tulkun_final_snapshot_pairs(
                COUNT + "\\n" + "\\n".join(good_rows) + "\\n" + END,
                EXPECTED, 2,
            )
        with self.assertRaisesRegex(ValueError, "out of order"):
            parse_tulkun_final_snapshot_pairs(
                END + "\\n" + BEGIN + "\\n" + COUNT + "\\n"
                + "\\n".join(good_rows),
                EXPECTED, 2,
            )

    def test_static_snapshot_parser_rejects_duplicate_and_missing_records(self):
        with self.assertRaisesRegex(ValueError, "duplicate endpoint pair"):
            parse_tulkun_snapshot_result_lines(
                "\\n".join([
                    result("edge-a", "edge-b", True),
                    result("edge-a", "edge-b", True),
                ]),
                EXPECTED,
            )
        with self.assertRaisesRegex(ValueError, "missing endpoint pairs"):
            parse_tulkun_snapshot_result_lines(
                result("edge-a", "edge-b", True), EXPECTED
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
