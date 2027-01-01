#!/usr/bin/env python3
"""Validate and package the full generalized RQ1 experiment.

Consumes the ten per-seed JSON files and three auxiliary JSON files already
in results/full-generalized-v1. It does not rerun the experiment.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
REPO_URL = "https://github.com/hkhmycodes/DSRVM"
SOURCE_BRANCH = "feature/rq1-general-semantics-device-decomposition"
SOURCE_COMMIT = "476493da75f5867564ef789cbc957eb52be64298"
SOURCE_PATH = "DSRVM_RQ2/exp1"
SEEDS = (1, 2, 3, 4, 5)
CLASSES = (
    "blackhole", "loop", "wrong_next_hop", "waypoint",
    "priority_shadowing", "rewrite", "link_failure", "clean_control",
)
LABELS = {
    "blackhole": "Blackhole", "loop": "Loop",
    "wrong_next_hop": "Wrong next hop", "waypoint": "Waypoint",
    "priority_shadowing": "Priority shadowing", "rewrite": "Rewrite",
    "link_failure": "Link failure", "clean_control": "Clean control",
}
EVENTS = ("add", "modify", "remove", "link_down", "link_up")
PROFILE = {
    "dnf_prob": 0.25, "rewrite_prob": 0.25,
    "general_match_prob": 0.4, "general_rewrite_prob": 0.4,
}


class ValidationError(RuntimeError):
    pass


def need(ok, message):
    if not ok:
        raise ValidationError(message)


def read_json(path):
    need(path.is_file(), f"Missing required file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"Invalid JSON in {path}: {exc}") from exc
    need(isinstance(value, dict), f"Expected JSON object: {path}")
    return value


def check_profile(profile, label):
    for key, expected in PROFILE.items():
        value = profile.get(key)
        need(isinstance(value, (int, float)) and math.isclose(
            float(value), expected, rel_tol=0.0, abs_tol=1e-12
        ), f"{label}: profile mismatch for {key}: {value!r}")


def check_failures(data, keys, label):
    for key in keys:
        value = data.get(key)
        need(isinstance(value, list), f"{label}: missing failure list {key}")
        need(not value, f"{label}: {key} contains {len(value)} failure(s)")


def check_A(x, seed):
    label = f"Part A seed {seed}"
    need(x.get("part") == "A" and x.get("seed") == seed, f"{label}: wrong identity")
    check_profile(x.get("profile", {}), label)
    need(x.get("per_class_target") == 25 and x.get("n_classes") == 8
         and x.get("n_instances") == 200, f"{label}: wrong quota")
    need(x.get("invariants_checked") is True, f"{label}: invariants disabled")
    need(x.get("n_instances_with_f_mismatch") == 0
         and x.get("n_witness_failures") == 0, f"{label}: mismatch/witness failure")
    check_failures(x, ("disagreements", "f_mismatches", "invariant_failures",
                       "decomposition_failures"), label)
    per_class = x.get("per_class", {})
    need(set(per_class) == set(CLASSES), f"{label}: unexpected fault classes")
    for fault, row in per_class.items():
        need(row.get("instances") == 25, f"{label}/{fault}: expected 25 cases")
        for key in ("f_ok_clean", "f_ok_mut", "agree", "witness_ok"):
            need(row.get(key) == 25, f"{label}/{fault}: {key} is not 25")
        need(row.get("n_f_mismatch_states") == 0,
             f"{label}/{fault}: forwarding mismatch")
    attempts = x.get("attempts_per_class", {})
    need(set(attempts) == set(CLASSES)
         and all(isinstance(v, int) and v >= 25 for v in attempts.values()),
         f"{label}: invalid attempts_per_class")
    need(sum(attempts.values()) == x.get("n_attempts"),
         f"{label}: n_attempts does not match attempts_per_class")
    cov = x.get("coverage", {})
    rules = cov.get("rules", 0)
    need(isinstance(rules, int) and rules > 0, f"{label}: no rule coverage")
    for key in ("rules_dnf", "rules_rewrite", "rules_general_match"):
        need(isinstance(cov.get(key), int) and 0 <= cov[key] <= rules,
             f"{label}: invalid {key}")
    need(isinstance(cov.get("general_rewrite_bits"), int)
         and cov["general_rewrite_bits"] >= 0, f"{label}: invalid rewrite-bit coverage")


def check_B(x, seed):
    label = f"Part B seed {seed}"
    need(x.get("part") == "B" and x.get("seed") == seed, f"{label}: wrong identity")
    check_profile(x.get("profile", {}), label)
    need(x.get("n_scenarios") == 50 and x.get("n_events") == 1000
         and x.get("n_states") == 1050, f"{label}: wrong scenario/state/event quota")
    need(x.get("invariants_checked") is True, f"{label}: invariants disabled")
    need(x.get("n_records_with_f_mismatch") == 0, f"{label}: forwarding mismatch")
    check_failures(x, ("disagreements", "f_mismatches", "locality_failures",
                       "invariant_failures", "witness_failures",
                       "decomposition_failures", "incremental_failures"), label)
    verdicts = x.get("verdict_hist", {})
    need(set(verdicts) == {"VALID", "INVALID"}
         and sum(verdicts.values()) == 1050, f"{label}: invalid verdict histogram")
    need(sum(x.get("intent_hist", {}).values()) == 50,
         f"{label}: intent histogram does not sum to 50")
    events = x.get("event_hist", {})
    need(set(events) == set(EVENTS) and sum(events.values()) == 1000,
         f"{label}: invalid event histogram")
    dc = x.get("dynamic_coverage", {})
    for bucket, event in (("added", "add"), ("modified", "modify"), ("removed", "remove")):
        row = dc.get(bucket, {})
        need(row.get("rules") == events[event], f"{label}: {bucket} coverage/event mismatch")
        for key in ("general_match_ast_rules", "general_rewrite_rules"):
            need(isinstance(row.get(key), int) and 0 <= row[key] <= row["rules"],
                 f"{label}: invalid {bucket}.{key}")
        all_bits = row.get("rewrite_output_bits")
        gen_bits = row.get("general_rewrite_output_bits")
        need(isinstance(all_bits, int) and all_bits >= 0
             and isinstance(gen_bits, int) and 0 <= gen_bits <= all_bits,
             f"{label}: invalid {bucket} rewrite-bit counters")
    fields = dc.get("modified_fields", {})
    for key in ("match", "rewrite", "match_to_general_ast", "rewrite_to_general_ast"):
        need(isinstance(fields.get(key), int) and fields[key] >= 0,
             f"{label}: invalid modified_fields.{key}")
    need(fields["match"] <= dc["modified"]["rules"]
         and fields["rewrite"] <= dc["modified"]["rules"]
         and fields["match_to_general_ast"] <= fields["match"]
         and fields["rewrite_to_general_ast"] <= fields["rewrite"],
         f"{label}: modified-field counter inconsistency")


def check_auxiliary(folder):
    tm = read_json(folder / "tablemiss.json")
    st = read_json(folder / "selftest.json")
    gs = read_json(folder / "generalized_selftest.json")
    need(tm.get("pass") is True and tm.get("all_sources_dropped_pointwise") is True,
         "Table-miss test failed")
    raises = tm.get("no_table_miss_raises", {})
    need(raises.get("dsrvm") is True and raises.get("oracle") is True,
         "Table-miss exception check failed")
    need(st.get("baseline_clean") is True and st.get("all_detected") is True
         and st.get("n_mutants") == 11 and st.get("n_detected") == 11,
         "Injected-bug self-test failed")
    checks = gs.get("checks", {})
    need(gs.get("all_passed") is True and bool(checks)
         and all(v is True for v in checks.values()),
         "Generalized/device-decomposition self-test failed")
    return {
        "tablemiss_pass": True,
        "injected_bug_selftest": {"pass": True, "mutants": 11, "detected": 11},
        "generalized_selftest": {"pass": True, "checks": checks},
    }


def aggregate(A, B, auxiliary, folder):
    classes = {key: Counter() for key in CLASSES}
    acov = Counter()
    for x in A:
        acov.update(x["coverage"])
        for fault, row in x["per_class"].items():
            classes[fault].update(row)
    events, intents, verdicts = Counter(), Counter(), Counter()
    dynamic = {key: Counter() for key in ("added", "modified", "removed")}
    modified_fields = Counter()
    for x in B:
        events.update(x["event_hist"])
        intents.update(x["intent_hist"])
        verdicts.update(x["verdict_hist"])
        for key in dynamic:
            dynamic[key].update(x["dynamic_coverage"][key])
        modified_fields.update(x["dynamic_coverage"]["modified_fields"])

    names = ([f"partA_seed{s}.json" for s in SEEDS]
             + [f"partB_seed{s}.json" for s in SEEDS]
             + ["tablemiss.json", "selftest.json", "generalized_selftest.json"])
    hashes = {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
              for name in names}
    totals = {
        "partA_instances": sum(x["n_instances"] for x in A),
        "partA_attempts": sum(x["n_attempts"] for x in A),
        "partA_rules": acov["rules"],
        "partA_general_match_ast_rules": acov["rules_general_match"],
        "partA_general_rewrite_output_bits": acov["general_rewrite_bits"],
        "partB_scenarios": sum(x["n_scenarios"] for x in B),
        "partB_states": sum(x["n_states"] for x in B),
        "partB_events": sum(x["n_events"] for x in B),
        "partB_valid_states": verdicts["VALID"],
        "partB_invalid_states": verdicts["INVALID"],
        "device_fragment_rebuilds": sum(x["device_fragment_rebuilds"] for x in B),
    }
    expected = {
        "partA_instances": 1000, "partB_scenarios": 250,
        "partB_states": 5250, "partB_events": 5000,
    }
    for key, value in expected.items():
        need(totals[key] == value, f"Aggregate {key}: expected {value}, got {totals[key]}")
    need(totals["partB_valid_states"] + totals["partB_invalid_states"] == 5250,
         "Aggregate verdict counts do not sum to Part B states")

    return {
        "schema_version": "1.0",
        "experiment": "full-generalized-v1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "processor_version": VERSION,
        "profile": PROFILE,
        "provenance": {
            "repository": REPO_URL, "source_branch": SOURCE_BRANCH,
            "source_commit": SOURCE_COMMIT, "source_path": SOURCE_PATH,
            "source_commit_url": f"{REPO_URL}/tree/{SOURCE_COMMIT}/{SOURCE_PATH}",
            "experiment_command": (
                "./run_exp1.sh --seeds 1 2 3 4 5 --per-class 25 --scenarios 50 "
                "--events 20 --jobs 1 --general-match-prob 0.4 "
                "--general-rewrite-prob 0.4 --out results/full-generalized-v1"
            ),
            "input_sha256": hashes,
        },
        "parameters": {
            "seeds": list(SEEDS), "fault_classes": list(CLASSES),
            "instances_per_class_per_seed": 25,
            "scenarios_per_seed": 50, "events_per_scenario": 20,
        },
        "totals": totals,
        "partA": {
            "per_class": {key: dict(classes[key]) for key in CLASSES},
            "coverage": dict(acov),
        },
        "partB": {
            "event_hist": {key: events[key] for key in EVENTS},
            "intent_hist": dict(intents),
            "verdict_hist": {"VALID": verdicts["VALID"], "INVALID": verdicts["INVALID"]},
            "dynamic_coverage": {key: dict(dynamic[key]) for key in dynamic},
            "modified_fields": dict(modified_fields),
        },
        "auxiliary_checks": auxiliary,
        "validation": {
            "partA_failure_count": 0,
            "partB_failure_count": 0,
            "dynamic_coverage_accounting": True,
            "invariants_enabled": True,
            "overall": "PASS",
        },
        "per_seed": {
            "partA": [
                {"seed": x["seed"], "instances": x["n_instances"],
                 "attempts": x["n_attempts"], "coverage": x["coverage"]}
                for x in A
            ],
            "partB": [
                {"seed": x["seed"], "scenarios": x["n_scenarios"],
                 "states": x["n_states"], "events": x["n_events"],
                 "event_hist": x["event_hist"], "verdict_hist": x["verdict_hist"],
                 "device_fragment_rebuilds": x["device_fragment_rebuilds"],
                 "dynamic_coverage": x["dynamic_coverage"]}
                for x in B
            ],
        },
    }


def write_additional_outputs(agg, out):
    a, b, t = agg["partA"], agg["partB"], agg["totals"]
    # Compact Part B event table.
    rows = [r"\begin{tabular}{lrr}", r"\hline",
            r"Event & Count & Share (\%) \\", r"\hline"]
    for event in EVENTS:
        count = b["event_hist"][event]
        rows.append(f"\\texttt{{{event}}} & {count} & {100*count/t['partB_events']:.1f} \\\\")
    rows.extend([r"\hline", r"\end{tabular}"])
    (out / "table_partB_events.tex").write_text("\n".join(rows) + "\n", encoding="utf-8")

    rows = [r"\begin{tabular}{lrrrr}", r"\hline",
            r"Rule version & Count & Match AST & Rewrite rules & General/all bits \\", r"\hline"]
    for key, label in (("added", "Added"), ("modified", "Modified"), ("removed", "Removed")):
        x = b["dynamic_coverage"][key]
        rows.append(f"{label} & {x['rules']} & {x['general_match_ast_rules']} "
                    f"& {x['general_rewrite_rules']} "
                    f"& {x['general_rewrite_output_bits']}/{x['rewrite_output_bits']} \\\\")
    rows.extend([r"\hline", r"\end{tabular}"])
    (out / "table_dynamic_coverage.tex").write_text("\n".join(rows) + "\n", encoding="utf-8")

    pa = {x["seed"]: x for x in agg["per_seed"]["partA"]}
    pb = {x["seed"]: x for x in agg["per_seed"]["partB"]}
    fields = ["seed", "partA_instances", "partA_attempts", "partA_rules",
              "partA_general_match_ast_rules", "partA_general_rewrite_output_bits",
              "partB_scenarios", "partB_states", "partB_events",
              "partB_valid_states", "partB_invalid_states", "device_fragment_rebuilds"]
    fields.extend(f"event_{x}" for x in EVENTS)
    with (out / "per_seed_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for seed in SEEDS:
            x, y = pa[seed], pb[seed]
            row = {
                "seed": seed, "partA_instances": x["instances"],
                "partA_attempts": x["attempts"], "partA_rules": x["coverage"]["rules"],
                "partA_general_match_ast_rules": x["coverage"]["rules_general_match"],
                "partA_general_rewrite_output_bits": x["coverage"]["general_rewrite_bits"],
                "partB_scenarios": y["scenarios"], "partB_states": y["states"],
                "partB_events": y["events"], "partB_valid_states": y["verdict_hist"]["VALID"],
                "partB_invalid_states": y["verdict_hist"]["INVALID"],
                "device_fragment_rebuilds": y["device_fragment_rebuilds"],
            }
            row.update({f"event_{ev}": y["event_hist"].get(ev, 0) for ev in EVENTS})
            writer.writerow(row)

    (out / "aggregate_results.json").write_text(
        json.dumps(agg, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    sums = [f"{digest}  {name}" for name, digest in sorted(agg["provenance"]["input_sha256"].items())]
    (out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")

    # Add exact provenance and experiment-profile note to the existing report.py output.
    report = out / "report.md"
    existing = report.read_text(encoding="utf-8") if report.exists() else "# RQ1 report\n"
    note = [
        "", "## Reproducibility and profile note", "",
        f"- Exact source/results commit: {agg['provenance']['source_commit']}",
        f"- Source tree: {agg['provenance']['source_commit_url']}",
        "- This is the full-generalized-v1 profile; do not pool it with the legacy-profile RQ1 run.",
        "- No OVS cross-check was run in this generalized-v1 experiment folder.",
        "- INVALID in Part B is an intent-violation verdict, not an implementation failure.",
        "- Part B uncertainty bounds use 250 independent scenarios, not 5,250 correlated states.",
        "- Device-wise decomposition is in-process; this experiment is not a distributed-control-plane deployment.",
        "",
        "See aggregate_results.json for seed-level summaries, input hashes, parameters, and provenance.",
        "",
    ]
    report.write_text(existing.rstrip() + "\n" + "\n".join(note), encoding="utf-8")


def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Validate and package full generalized RQ1 results.")
    parser.add_argument("--in-dir", type=Path, default=Path("results/full-generalized-v1"))
    parser.add_argument("--out-dir", type=Path, default=None)
    args = parser.parse_args()
    folder = args.in_dir.resolve()
    out = (args.out_dir or args.in_dir).resolve()
    out.mkdir(parents=True, exist_ok=True)

    try:
        for part in ("partA", "partB"):
            found = sorted(p.name for p in folder.glob(f"{part}_seed*.json"))
            expected = [f"{part}_seed{s}.json" for s in SEEDS]
            need(found == expected, f"{part}: expected {expected}, found {found}")
        A = [read_json(folder / f"partA_seed{s}.json") for s in SEEDS]
        B = [read_json(folder / f"partB_seed{s}.json") for s in SEEDS]
        for seed, row in zip(SEEDS, A):
            check_A(row, seed)
        for seed, row in zip(SEEDS, B):
            check_B(row, seed)
        auxiliary = check_auxiliary(folder)
        agg = aggregate(A, B, auxiliary, folder)

        # Use the established experiment report generator for its detailed Part A table/report.
        report_script = here / "report.py"
        command = [sys.executable, str(report_script), "--in-dir", str(folder),
                   "--out", str(out / "report.md")]
        completed = subprocess.run(command, cwd=str(here), check=False)
        need(completed.returncode == 0, "Existing exp1 report.py returned a failure status")
        write_additional_outputs(agg, out)
        print("[RQ1 full-generalized-v1] PASS")
        print(f"Part A: {agg['totals']['partA_instances']} scenarios; "
              f"Part B: {agg['totals']['partB_scenarios']} scenarios, "
              f"{agg['totals']['partB_events']} events.")
        print(f"Generated report, LaTeX tables, CSV, aggregate JSON and checksums in {out}")
        print("Next: run plot_full_generalized.py to create the SVG diagrams.")
        return 0
    except (ValidationError, OSError, KeyError, TypeError, ValueError) as exc:
        print(f"[RQ1 full-generalized-v1] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
