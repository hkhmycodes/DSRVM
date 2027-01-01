"""Part A: fault-directed semantic tests.

* Exactly `--per-class` accepted instances per fault class.
* The primary check is pointwise equality f_DSRVM = f_oracle on every state of
  X, on the clean and on the mutated snapshot.
* Verdict agreement (validity and violation kind) and witness replay.
* Model invariants (disjointness, sum = chi, Phi_t encoding) on the mutated
  snapshot, evaluated pointwise.
* Static-topology isolation on the same instances: DSRVM is re-run with the
  link state frozen to the initial topology; oracle-confirmed violations that
  it fails to report are counted per class.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

import checks
import dsrvm
import oracle
import generator
import invariants
from common import Snapshot


def run(args):
    rng = random.Random(args.seed)
    classes = generator.FAULT_CLASSES
    n_classes = len(classes)
    per_class = (args.per_class if args.per_class is not None
                 else max(1, args.instances // n_classes))
    target_total = per_class * n_classes

    accepted = {fc: 0 for fc in classes}
    tried = Counter()
    rows = []
    disagreements = []
    f_mismatches = []
    invariant_failures = []
    decomposition_failures = []
    coverage = Counter()

    attempts = 0
    max_attempts = target_total * 200

    while any(accepted[fc] < per_class for fc in classes):
        if attempts >= max_attempts:
            raise RuntimeError(
                f"could not reach quota {per_class} per class within "
                f"{max_attempts} attempts: accepted={accepted}")
        attempts += 1

        candidates = [fc for fc in classes if accepted[fc] < per_class]
        fault = rng.choice(candidates)
        tried[fault] += 1

        b = rng.choice([4, 6, 8])
        n_dev = rng.randint(3, 10)
        ctx, link, physical = generator.random_topology(rng, b, n_dev)
        avoid = (tuple(rng.sample(range(b), rng.randint(1, 2)))
                 if fault == "rewrite" else ())
        rules = generator.random_rules(rng, ctx, per_device=3, avoid=avoid)
        clean = generator.snapshot(ctx, rules, link, physical)
        S = generator.source_set(ctx, rng, ingress=args.ingress)

        inst = None
        for _ in range(args.max_attempts):
            inst = generator.make_fault_instance(rng, ctx, clean, S, fault)
            if inst is not None: break
        if inst is None: continue

        mut, intent, fault = inst
        i = sum(accepted.values())
        accepted[fault] += 1

        # ---- device-wise relation decomposition/composition on clean state
        bad_dec, relation_bad = checks.decomposition_mismatches(ctx, clean)
        if bad_dec or relation_bad:
            decomposition_failures.append({"instance": i, "fault": fault,
                "state": "clean", "state_mismatches": len(bad_dec),
                "relation_mismatch": relation_bad})

        # ---- primary check: pointwise forwarding equality
        _, bad_c, wit_c = checks.forwarding_mismatches(ctx, clean)
        _, bad_m, wit_m = checks.forwarding_mismatches(ctx, mut)
        bad_dec, relation_bad = checks.decomposition_mismatches(ctx, mut)
        if bad_dec or relation_bad:
            decomposition_failures.append({"instance": i, "fault": fault,
                "state": "mutated", "state_mismatches": len(bad_dec),
                "relation_mismatch": relation_bad})
        for label, bad, wit in (("clean", bad_c, wit_c), ("mutated", bad_m, wit_m)):
            if bad:
                f_mismatches.append({"instance": i, "fault": fault,
                                     "state": label, "n_states": len(bad),
                                     "witness": wit})

        # ---- verdict agreement and witness replay
        t0 = time.perf_counter()
        v_d = dsrvm.verify(ctx, mut, intent)
        t1 = time.perf_counter()
        v_o = oracle.verify(ctx, mut, intent)
        t2 = time.perf_counter()
        why = checks.compare_verdicts(v_d, v_o)
        if why:
            disagreements.append({
                "fault": fault, "seed": args.seed, "instance": i, "why": why,
                "dsrvm": str(v_d), "oracle": str(v_o)})
        witness_ok = checks.replay_witness(ctx, mut, intent, v_d)

        # ---- static-topology isolation (same instance)
        frozen = Snapshot(rules=mut.rules, link=dict(clean.link),
                          physical=dict(clean.physical))
        v_static = dsrvm.verify(ctx, frozen, intent)
        static_missed = (not v_o.valid) and v_static.valid

        # ---- invariants
        if not args.no_invariants:
            eff = dsrvm.effective_matches(ctx, mut)
            inv_fail = []
            inv_fail += invariants.check_disjointness(ctx, mut, eff=eff)
            inv_fail += invariants.check_sum_is_chi(ctx, mut, eff=eff)
            exhaustive = (b <= 4 and (1 << b) * (n_dev + 1) <= args.exhaustive_max_states)
            inv_fail += invariants.check_encoding(ctx, mut, eff=eff,
                                                  exhaustive=exhaustive)
            if inv_fail:
                invariant_failures.append({"instance": i, "fault": fault,
                                           "failures": inv_fail[:5]})

        # ---- coverage of the generated fragment
        for r in mut.rules:
            if r.is_table_miss: continue
            coverage["rules"] += 1
            coverage["rules_dnf"] += int(r.match_expr is None and bool(r.match_alt))
            coverage["rules_rewrite"] += int(
                r.rewrite != generator.identity_rewrite(ctx.b))
            coverage["rules_general_match"] += int(r.match_expr is not None)
            coverage["general_rewrite_bits"] += sum(
                1 for expr in r.rewrite
                if expr[0] not in ("const", "var", "not")
                or (expr[0] == "not" and not isinstance(expr[1], int)))

        rows.append({
            "fault": fault, "b": b, "devices": n_dev,
            "S_size": len(intent.S),
            "S_raw_size": intent.meta.get("raw_S_size", len(intent.S)),
            "f_ok_clean": not bad_c, "f_ok_mut": not bad_m,
            "n_f_mismatch": len(bad_c) + len(bad_m),
            "dsrvm_invalid": not v_d.valid, "oracle_invalid": not v_o.valid,
            "agree": not why, "witness_ok": witness_ok,
            "static_missed": static_missed,
            "dsrvm_ms": (t1 - t0) * 1e3, "oracle_ms": (t2 - t1) * 1e3,
        })

    per_class_stats = defaultdict(Counter)
    for r in rows:
        c = per_class_stats[r["fault"]]
        c["instances"] += 1
        c["f_ok_clean"] += int(r["f_ok_clean"])
        c["f_ok_mut"] += int(r["f_ok_mut"])
        c["n_f_mismatch_states"] += r["n_f_mismatch"]
        c["oracle_invalid"] += int(r["oracle_invalid"])
        c["dsrvm_invalid"] += int(r["dsrvm_invalid"])
        c["agree"] += int(r["agree"])
        c["witness_ok"] += int(r["witness_ok"])
        c["static_missed"] += int(r["static_missed"])
        c["S_size_sum"] += r["S_size"]
        c["S_raw_size_sum"] += r["S_raw_size"]

    return {
        "part": "A", "seed": args.seed,
        "profile": {"dnf_prob": generator.PROFILE.dnf_prob,
                    "rewrite_prob": generator.PROFILE.rewrite_prob,
                    "general_match_prob": generator.PROFILE.general_match_prob,
                    "general_rewrite_prob": generator.PROFILE.general_rewrite_prob,
                    "ingress": args.ingress},
        "per_class_target": per_class, "n_classes": n_classes,
        "n_instances": len(rows), "n_attempts": attempts,
        "attempts_per_class": dict(tried),
        "n_instances_with_f_mismatch": len({m["instance"] for m in f_mismatches}),
        "coverage": dict(coverage),
        "per_class": {k: dict(v) for k, v in per_class_stats.items()},
        "disagreements": disagreements,
        "f_mismatches": f_mismatches,
        "invariant_failures": invariant_failures,
        "decomposition_failures": decomposition_failures,
        "n_witness_failures": sum(1 for r in rows if not r["witness_ok"]),
        "invariants_checked": not args.no_invariants,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--instances", type=int, default=200)
    ap.add_argument("--per-class", type=int, default=None)
    ap.add_argument("--ingress", type=int, default=1)
    ap.add_argument("--max-attempts", type=int, default=40)
    ap.add_argument("--no-invariants", action="store_true")
    ap.add_argument("--exhaustive-max-states", type=int, default=200,
                    help="exhaustive Phi_t validation only when b<=4 and |X| "
                         "is at most this")
    ap.add_argument("--out", type=Path, required=True)
    generator.add_cli_args(ap)
    args = ap.parse_args()
    generator.configure_from_args(args)

    out = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2))

    print(f"[Part A] seed={args.seed} instances={out['n_instances']} "
          f"(target {out['per_class_target']}/class) "
          f"f_mismatch_instances={out['n_instances_with_f_mismatch']} "
          f"verdict_disagreements={len(out['disagreements'])} "
          f"witness_failures={out['n_witness_failures']} "
          f"invariant_failures={len(out['invariant_failures'])}")
    for fault, c in sorted(out["per_class"].items()):
        print(f"  {fault:<20} n={c.get('instances',0):<4} "
              f"f_ok={c.get('f_ok_clean',0)}/{c.get('f_ok_mut',0)} "
              f"oracle_INV={c.get('oracle_invalid',0):<4} "
              f"dsrvm_INV={c.get('dsrvm_invalid',0):<4} "
              f"agree={c.get('agree',0):<4} "
              f"static_missed={c.get('static_missed',0)}")
    return 1 if (out["disagreements"] or out["f_mismatches"]
                 or out["invariant_failures"] or out["decomposition_failures"]
                 or out["n_witness_failures"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
