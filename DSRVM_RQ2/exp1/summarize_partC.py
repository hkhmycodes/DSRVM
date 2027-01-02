"""Aggregate deterministic multi-seed RQ1 Part C outputs."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_seed(input_dir: Path, seed: int) -> dict:
    path = input_dir / "seed-{}.json".format(seed)
    if not path.is_file():
        raise FileNotFoundError("missing Part C result: {}".format(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("part") != "C" or data.get("seed") != seed:
        raise ValueError("unexpected Part C identity in {}".format(path))
    return data


def aggregate(results):
    first = results[0]
    config_sha = first["configuration_sha256"]
    source_commit = first.get("source_commit")
    for result in results:
        if result["configuration_sha256"] != config_sha:
            raise ValueError("configuration hash differs across seeds")
        if result.get("source_commit") != source_commit:
            raise ValueError("source commit differs across seeds")

    rows = [row for result in results for row in result["results"]]
    faults = sorted({row["fault"] for row in rows})
    monitors = Counter(row["dfa_name"] for row in rows)
    source_rows = [source for row in rows for source in row["source_checks"]]
    per_fault = {}
    for fault in faults:
        group = [row for row in rows if row["fault"] == fault]
        per_fault[fault] = {
            "instances": len(group),
            "passed": sum(bool(row["pass"]) for row in group),
            "legacy_dfa_witness_equal": sum(
                bool(row["legacy_dfa_witness_equal"]) for row in group),
            "dfa_oracle_verdict_agree": sum(
                bool(row["dfa_oracle_verdict_agree"]) for row in group),
            "dfa_witness_replayed": sum(
                bool(row["dfa_witness_replayed"]) for row in group),
            "source_checks": sum(len(row["source_checks"]) for row in group),
            "source_acceptance_agree": sum(
                int(row["source_checks_passed"]) for row in group),
        }

    total = len(rows)
    summary = {
        "part": "C",
        "title": "DFA-based trace-intent conformance",
        "source_commit": source_commit,
        "configuration": first["configuration"],
        "configuration_sha256": config_sha,
        "seeds": [result["seed"] for result in results],
        "n_instances": total,
        "n_passed": sum(bool(row["pass"]) for row in rows),
        "n_failures": sum(not bool(row["pass"]) for row in rows),
        "legacy_dfa_witness_equal": sum(
            bool(row["legacy_dfa_witness_equal"]) for row in rows),
        "dfa_oracle_verdict_agree": sum(
            bool(row["dfa_oracle_verdict_agree"]) for row in rows),
        "dfa_witness_replayed": sum(
            bool(row["dfa_witness_replayed"]) for row in rows),
        "n_source_checks": len(source_rows),
        "source_legacy_dfa_equal": sum(
            bool(source["legacy_dfa_equal"]) for source in source_rows),
        "source_dfa_reference_equal": sum(
            bool(source["dfa_reference_equal"]) for source in source_rows),
        "monitor_counts": dict(monitors),
        "per_fault": per_fault,
        "per_seed": [
            {
                "seed": result["seed"],
                "instances": result["n_instances"],
                "passed": result["n_instances"] - result["n_failures"],
                "failures": result["n_failures"],
                "scenario_records_sha256": result["scenario_records_sha256"],
            }
            for result in results
        ],
        "pass": all(result.get("pass") for result in results)
                and total > 0
                and all(bool(row["pass"]) for row in rows),
    }
    return summary, rows


def render_report(summary):
    lines = [
        "# RQ1 Part C — DFA-Based Trace-Intent Conformance",
        "",
        "**Status:** {}".format("PASS" if summary["pass"] else "FAIL"),
        "",
        "- Source commit: `{}`".format(summary["source_commit"]),
        "- Seeds: {}".format(", ".join(str(x) for x in summary["seeds"])),
        "- Instances: {}".format(summary["n_instances"]),
        "- Configuration SHA-256: `{}`".format(
            summary["configuration_sha256"]),
        "- This experiment compares legacy Python trace predicates with",
        "  equivalent DFA monitors over the same generated RQ1 instances.",
        "- No latency or speedup claim is made by this conformance report.",
        "",
        "## Per-seed results",
        "",
        "| Seed | Instances | Passed | Failures | Scenario-record SHA-256 |",
        "|---:|---:|---:|---:|---|",
    ]
    for row in summary["per_seed"]:
        lines.append(
            "| {seed} | {instances} | {passed} | {failures} | `{scenario_records_sha256}` |"
            .format(**row)
        )
    lines += [
        "",
        "## Aggregate checks",
        "",
        "| Check | Passed / total |",
        "|---|---:|",
        "| Legacy predicate vs DFA verdict and witness | {}/{} |".format(
            summary["legacy_dfa_witness_equal"], summary["n_instances"]),
        "| DFA DSRVM vs procedural-reference verdict | {}/{} |".format(
            summary["dfa_oracle_verdict_agree"], summary["n_instances"]),
        "| DFA witness replay | {}/{} |".format(
            summary["dfa_witness_replayed"], summary["n_instances"]),
        "| Per-source legacy/DFA trace acceptance | {}/{} |".format(
            summary["source_legacy_dfa_equal"], summary["n_source_checks"]),
        "| Per-source production/reference DFA acceptance | {}/{} |".format(
            summary["source_dfa_reference_equal"], summary["n_source_checks"]),
        "",
        "## Fault-class coverage",
        "",
        "| Fault class | Instances | Passed | Predicate/DFA witness equal | Oracle agrees | Witness replay |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for fault, row in sorted(summary["per_fault"].items()):
        lines.append(
            "| {} | {} | {} | {} | {} | {} |".format(
                fault, row["instances"], row["passed"],
                row["legacy_dfa_witness_equal"],
                row["dfa_oracle_verdict_agree"],
                row["dfa_witness_replayed"],
            )
        )
    lines += [
        "",
        "## DFA monitor coverage",
        "",
        "| DFA | Instances |",
        "|---|---:|",
    ]
    for name, count in sorted(summary["monitor_counts"].items()):
        lines.append("| {} | {} |".format(name, count))
    lines += [
        "",
        "The generated scenarios use the existing RQ1 fault-directed generator.",
        "A scenario passes only when the legacy and DFA paths return the same",
        "verdict and concrete witness, the procedural reference agrees with the",
        "DFA result, and the DFA witness replays. The ordered-waypoint and",
        "bounded-visit network fixtures are tested separately by",
        "`python dfa_selftest.py` and the CI workflow.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    results = [load_seed(args.input_dir, seed) for seed in args.seeds]
    summary, rows = aggregate(results)
    args.out_dir.mkdir(parents=True, exist_ok=True)

    summary_path = args.out_dir / "summary.json"
    report_path = args.out_dir / "report.md"
    csv_path = args.out_dir / "per_scenario.csv"
    source_csv_path = args.out_dir / "per_source.csv"

    summary_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")
    report_path.write_text(render_report(summary), encoding="utf-8")
    if rows:
        fieldnames = list(rows[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    source_rows = []
    for row in rows:
        for source in row["source_checks"]:
            source_rows.append({
                "seed": row["seed"],
                "instance": row["instance"],
                "fault": row["fault"],
                "dfa_name": row["dfa_name"],
                "source_header": source["source"][0],
                "source_device": source["source"][1],
                "state_trace_json": json.dumps(source["state_trace"]),
                "device_word_json": json.dumps(source["device_word"]),
                "ports_json": json.dumps(source["ports"]),
                "outcome": source["outcome"],
                "legacy_accepts": source["legacy_accepts"],
                "dfa_accepts": source["dfa_accepts"],
                "reference_accepts": source["reference_accepts"],
                "legacy_dfa_equal": source["legacy_dfa_equal"],
                "dfa_reference_equal": source["dfa_reference_equal"],
            })
    if source_rows:
        with source_csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(source_rows[0].keys()))
            writer.writeheader()
            writer.writerows(source_rows)

    checksums = []
    for output_path in (summary_path, report_path, csv_path, source_csv_path):
        if output_path.exists():
            checksums.append("{}  {}".format(
                sha256_file(output_path), output_path.name))
    checksum_path = args.out_dir / "SHA256SUMS.txt"
    checksum_path.write_text("\n".join(checksums) + "\n", encoding="utf-8")

    print("[Part C summary] {} seeds={} instances={} failures={}".format(
        "PASS" if summary["pass"] else "FAIL",
        len(results), summary["n_instances"], summary["n_failures"]))
    return 0 if summary["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
