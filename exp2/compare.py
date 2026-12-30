#!/usr/bin/env python3
"""Check normalized same-workload verdicts from two Experiment 2 runs."""

import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dsrvm", type=Path)
    parser.add_argument("baseline", type=Path)
    args = parser.parse_args()
    try:
        dsrvm = json.loads(args.dsrvm.read_text())
        baseline = json.loads(args.baseline.read_text())
        for field in ("track", "workload_sha256"):
            if not dsrvm[field] or dsrvm[field] != baseline[field]:
                parser.error(f"different or missing {field}")
        expected = dsrvm["verdicts"]
        actual = baseline["verdicts"]
        if not isinstance(expected, list) or not isinstance(actual, list):
            parser.error("verdicts must be arrays")
        if not expected or len(expected) != len(actual):
            parser.error("verdict arrays must have the same nonzero length")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(f"invalid results: {error}")

    mismatches = [index for index, (left, right) in enumerate(zip(expected, actual))
                  if left != right]
    print(json.dumps({"track": dsrvm["track"], "snapshots": len(expected),
                      "baseline": baseline.get("tool"), "mismatch_indices": mismatches},
                     indent=2))
    return int(bool(mismatches))


if __name__ == "__main__":
    sys.exit(main())
