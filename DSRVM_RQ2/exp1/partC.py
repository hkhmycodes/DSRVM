"""RQ1 Part C: DFA/predicate conformance on fault-directed network instances.

Run from this directory, e.g.:
    python partC.py --seed 1 --per-class 25 --out output/partC/seed-1.json
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
import platform
from pathlib import Path
import random
import subprocess
import sys

import checks
import dsrvm
import generator
import oracle
from common import Intent
from dfa_properties import (
    dfa_any,
    dfa_blackhole_free,
    dfa_loop_free,
    dfa_reach,
    dfa_reach_avoid,
)


def dfa_for_legacy_intent(ctx, intent):
    """Build the DFA equivalent of a generator-produced legacy intent."""
    label = intent.label
    if label == "reach":
        return dfa_reach(ctx.dsink)
    if label.startswith("reach_avoid"):
        forbidden = intent.meta.get("forbidden_dev")
        if forbidden is None:
            raise ValueError("reach_avoid intent lacks forbidden_dev metadata")
        return dfa_reach_avoid(ctx.dsink, int(forbidden))
    if label == "loop_free":
        return dfa_loop_free(ctx.dsink)
    if label == "blackhole_free":
        return dfa_blackhole_free(ctx.dsink)

    # Local-constraint intents (not_next_hop, not_port, forbid_header,
    # preserve_bits) use pred_any() for the trace component.
    if label.startswith(("not_next_hop", "not_port", "forbid_header",
                         "preserve_bits")):
        return dfa_any(ctx.dsink)
    raise ValueError("no DFA builder registered for intent label {!r}".format(label))


def dfa_intent_from_legacy(ctx, intent):
    dfa = dfa_for_legacy_intent(ctx, intent)
    return Intent(
        Ctr=intent.Ctr,
        S=intent.S,
        T=intent.T,
        trace_pred=None,
        trace_dfa=dfa,
        label=intent.label + "[DFA]",
        meta=dict(intent.meta),
    )


def same_witness(left, right):
    """Compare verdict identity, including the concrete returned witness."""
    if left.valid != right.valid:
        return False
    if left.valid:
        return True
    if left.kind != right.kind:
        return False
    if left.kind == "loc":
        return left.state == right.state and left.rule_id == right.rule_id
    return (left.state == right.state and left.trace == right.trace)


def _one_scenario(ctx, mutated, legacy_intent, fault, seed, index):
    dfa_intent = dfa_intent_from_legacy(ctx, legacy_intent)

    # Compare the trace monitor result for every source independently. The
    # aggregate verifier may stop at its first counterexample, so this check
    # prevents later-source disagreements from being hidden.
    source_checks = []
    for source in legacy_intent.S:
        states, ports, outcome = oracle.terminal_trace(ctx, mutated, source)
        legacy_accepts = legacy_intent.accepts_trace(states, outcome)
        dfa_accepts = dfa_intent.accepts_trace(states, outcome)
        reference_accepts = oracle.trace_accepts_independent(
            dfa_intent, states, outcome)
        source_checks.append({
            "source": list(source),
            "state_trace": [list(state) for state in states],
            "device_word": [state[1] for state in states],
            "ports": list(ports),
            "outcome": outcome,
            "legacy_accepts": legacy_accepts,
            "dfa_accepts": dfa_accepts,
            "reference_accepts": reference_accepts,
            "legacy_dfa_equal": legacy_accepts == dfa_accepts,
            "dfa_reference_equal": dfa_accepts == reference_accepts,
        })
    source_acceptance_equal = all(
        item["legacy_dfa_equal"] and item["dfa_reference_equal"]
        for item in source_checks
    )

    # Same mutated snapshot, source set, target set, and local constraints.
    legacy_dsrvm = dsrvm.verify(ctx, mutated, legacy_intent)
    dfa_dsrvm = dsrvm.verify(ctx, mutated, dfa_intent)
    dfa_oracle = oracle.verify(ctx, mutated, dfa_intent)

    legacy_dfa_same = same_witness(legacy_dsrvm, dfa_dsrvm)
    dfa_oracle_same = not checks.compare_verdicts(dfa_dsrvm, dfa_oracle)
    dfa_witness_replayed = checks.replay_witness(
        ctx, mutated, dfa_intent, dfa_dsrvm)

    expected_valid = fault == "clean_control"
    expected_outcome = (
        dfa_dsrvm.valid == expected_valid
        and dfa_oracle.valid == expected_valid
    )

    return {
        "seed": seed,
        "instance": index,
        "fault": fault,
        "intent_label": legacy_intent.label,
        "dfa_name": dfa_intent.trace_dfa.name,
        "dfa_states": len(dfa_intent.trace_dfa.states),
        "dfa_transitions": len(dfa_intent.trace_dfa.transitions),
        "header_bits": ctx.b,
        "device_count": ctx.n,
        "rule_count": sum(not r.is_table_miss for r in mutated.rules),
        "rewritten_rule_count": sum(
            (not r.is_table_miss)
            and r.rewrite != generator.identity_rewrite(ctx.b)
            for r in mutated.rules
        ),
        "multi_cube_rule_count": sum(
            (not r.is_table_miss) and (not r.is_conjunctive())
            for r in mutated.rules
        ),
        "source_count": len(legacy_intent.S),
        "source_checks": source_checks,
        "source_acceptance_equal": source_acceptance_equal,
        "source_checks_passed": sum(
            item["legacy_dfa_equal"] and item["dfa_reference_equal"]
            for item in source_checks),
        "legacy_dsrvm_valid": legacy_dsrvm.valid,
        "dfa_dsrvm_valid": dfa_dsrvm.valid,
        "dfa_oracle_valid": dfa_oracle.valid,
        "legacy_dfa_witness_equal": legacy_dfa_same,
        "dfa_oracle_verdict_agree": dfa_oracle_same,
        "dfa_witness_replayed": dfa_witness_replayed,
        "expected_verdict_ok": expected_outcome,
        "pass": (
            legacy_dfa_same
            and dfa_oracle_same
            and dfa_witness_replayed
            and expected_outcome
            and source_acceptance_equal
        ),
        "legacy_verdict": str(legacy_dsrvm),
        "dfa_verdict": str(dfa_dsrvm),
        "oracle_dfa_verdict": str(dfa_oracle),
    }


def _git_head():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True,
            stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return os.environ.get("DSRVM_SOURCE_COMMIT")


def run(args):
    generator.configure_from_args(args)
    rng = random.Random(args.seed)
    fault_classes = generator.FAULT_CLASSES
    accepted = {fault: 0 for fault in fault_classes}
    tried = Counter()
    rows = []
    failures = []
    attempts = 0
    target_total = args.per_class * len(fault_classes)
    max_generation_attempts = target_total * args.generation_attempt_factor

    while any(accepted[fault] < args.per_class for fault in fault_classes):
        if attempts >= max_generation_attempts:
            raise RuntimeError(
                "could not reach Part C quotas within {} generation attempts; "
                "accepted={}".format(max_generation_attempts, accepted))
        attempts += 1
        candidates = [
            fault for fault in fault_classes
            if accepted[fault] < args.per_class
        ]
        fault = rng.choice(candidates)
        tried[fault] += 1

        header_bits = rng.choice((4, 6, 8))
        device_count = rng.randint(3, 10)
        ctx, link, physical = generator.random_topology(
            rng, header_bits, device_count)
        avoid = (
            tuple(rng.sample(
                range(header_bits), rng.randint(1, 2)))
            if fault == "rewrite" else ()
        )
        rules = generator.random_rules(
            rng, ctx, per_device=3, avoid=avoid)
        clean = generator.snapshot(ctx, rules, link, physical)
        source_states = generator.source_set(
            ctx, rng, ingress=args.ingress)

        instance = None
        for _ in range(args.max_mutation_attempts):
            instance = generator.make_fault_instance(
                rng, ctx, clean, source_states, fault)
            if instance is not None:
                break
        if instance is None:
            continue

        mutated, legacy_intent, fault = instance
        row = _one_scenario(
            ctx, mutated, legacy_intent, fault, args.seed, len(rows))
        rows.append(row)
        accepted[fault] += 1
        if not row["pass"]:
            failures.append(row)

    monitor_counts = Counter(row["dfa_name"] for row in rows)
    per_fault = {}
    for fault in fault_classes:
        group = [row for row in rows if row["fault"] == fault]
        per_fault[fault] = {
            "instances": len(group),
            "pass": sum(row["pass"] for row in group),
            "legacy_dfa_witness_equal": sum(
                row["legacy_dfa_witness_equal"] for row in group),
            "dfa_oracle_verdict_agree": sum(
                row["dfa_oracle_verdict_agree"] for row in group),
            "dfa_witness_replayed": sum(
                row["dfa_witness_replayed"] for row in group),
        }

    configuration = {
        "per_class_target": args.per_class,
        "fault_classes": list(fault_classes),
        "ingress": args.ingress,
        "dnf_prob": generator.PROFILE.dnf_prob,
        "rewrite_prob": generator.PROFILE.rewrite_prob,
        "ovs_subset": generator.PROFILE.ovs_subset,
        "max_mutation_attempts": args.max_mutation_attempts,
        "generation_attempt_factor": args.generation_attempt_factor,
    }
    configuration_sha256 = hashlib.sha256(
        json.dumps(configuration, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    rows_sha256 = hashlib.sha256(
        json.dumps(rows, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return {
        "part": "C",
        "title": "DFA-based trace-intent conformance",
        "seed": args.seed,
        "source_commit": _git_head(),
        "configuration": configuration,
        "configuration_sha256": configuration_sha256,
        "scenario_records_sha256": rows_sha256,
        "environment": {
            "python": sys.version,
            "python_version": platform.python_version(),
            "platform": platform.platform(),
        },
        "n_instances": len(rows),
        "n_generation_attempts": attempts,
        "attempts_by_fault": dict(tried),
        "accepted_by_fault": accepted,
        "monitor_counts": dict(monitor_counts),
        "per_fault": per_fault,
        "n_failures": len(failures),
        "failures": failures,
        "results": rows,
        "pass": len(rows) == target_total and not failures,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--per-class", type=int, default=25)
    parser.add_argument("--ingress", type=int, default=1)
    parser.add_argument("--max-mutation-attempts", type=int, default=40)
    parser.add_argument("--generation-attempt-factor", type=int, default=200)
    parser.add_argument("--out", type=Path, required=True)
    generator.add_cli_args(parser)
    args = parser.parse_args()

    result = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, sort_keys=True))
    status = "PASS" if result["pass"] else "FAIL"
    print("[Part C] {} seed={} instances={} failures={}".format(
        status, result["seed"], result["n_instances"], result["n_failures"]))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
