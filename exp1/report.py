"""Aggregate the Experiment 1 outputs into report.md and table_partA.tex.

Exit status is 1 if ANY check failed (disagreement, forwarding mismatch,
invariant/locality/witness failure, failed table-miss test, failed OVS
cross-check), so run_exp1.sh can be used in CI.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

CLASS_ORDER = ["blackhole", "loop", "wrong_next_hop", "waypoint",
               "priority_shadowing", "rewrite", "link_failure", "clean_control"]
CLASS_TEX = {"blackhole": "Blackhole", "loop": "Loop",
             "wrong_next_hop": "Wrong next hop", "waypoint": "Waypoint violation",
             "priority_shadowing": "Priority shadowing",
             "rewrite": "Rewrite violation", "link_failure": "Link failure",
             "clean_control": "Clean control"}


def load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def upper95_zero(n: int) -> str:
    """Rule of three: 95% upper bound on a failure rate after 0 failures in n."""
    return f"{3.0 / n:.2g}" if n > 0 else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    A = [load(p) for p in sorted(args.in_dir.glob("partA_seed*.json"))]
    B = [load(p) for p in sorted(args.in_dir.glob("partB_seed*.json"))]
    tm = [load(p) for p in sorted(args.in_dir.glob("tablemiss*.json"))]
    ovs = load(args.in_dir / "ovs.json")
    selftest = load(args.in_dir / "selftest.json")

    failed = []

    # ------------------------------------------------------------- Part A
    N_A = sum(d["n_instances"] for d in A)
    a_f_mis = sum(d["n_instances_with_f_mismatch"] for d in A)
    a_dis = sum(len(d["disagreements"]) for d in A)
    a_inv = sum(len(d["invariant_failures"]) for d in A)
    a_wit = sum(d.get("n_witness_failures", 0) for d in A)
    cls = {k: Counter() for k in CLASS_ORDER}
    cov = Counter()
    for d in A:
        for k, v in d["per_class"].items():
            cls.setdefault(k, Counter()).update(v)
        cov.update(d.get("coverage", {}))
    if a_f_mis or a_dis or a_inv or a_wit:
        failed.append("Part A")

    # ------------------------------------------------------------- Part B
    N_B = sum(d["n_scenarios"] for d in B)
    N_Bs = sum(d["n_states"] for d in B)
    N_Be = sum(d["n_events"] for d in B)
    b_f_mis = sum(d["n_records_with_f_mismatch"] for d in B)
    b_dis = sum(len(d["disagreements"]) for d in B)
    b_loc = sum(len(d["locality_failures"]) for d in B)
    b_inv = sum(len(d.get("invariant_failures", [])) for d in B)
    b_wit = sum(len(d.get("witness_failures", [])) for d in B)
    b_intents, b_events, b_verd = Counter(), Counter(), Counter()
    for d in B:
        b_intents.update(d.get("intent_hist", {}))
        b_events.update(d.get("event_hist", {}))
        b_verd.update(d.get("verdict_hist", {}))
    if b_f_mis or b_dis or b_loc or b_inv or b_wit:
        failed.append("Part B")

    tm_pass = bool(tm) and all(d.get("pass") for d in tm)
    if tm and not tm_pass: failed.append("table-miss")
    if ovs and not ovs.get("skipped") and ovs.get("n_mismatch", 0): failed.append("OVS")
    if selftest and not selftest.get("all_detected", True): failed.append("selftest")

    L = []
    L.append("# Experiment 1 --- Semantic Consistency (RQ1)\n")
    prof = (A[0].get("profile") if A else None) or {}
    L.append("**Scope.** Matches are disjunctions of conjunctive cubes "
             f"(extra-cube probability {prof.get('dnf_prob')}); rewrites are "
             f"per-bit `{{const,var,not}}` (non-identity probability "
             f"{prof.get('rewrite_prob')}); trace predicates come from "
             "`{reach, reach_avoid, loop_free, blackhole_free, any}`; local "
             "constraints from `{not_next_hop, not_port, forbid_header, "
             "preserve_bits}`.  Equal-priority ties are broken by the lower "
             "rule id.  The primary check is pointwise equality of the "
             "forwarding functions on every state of X.\n")
    L.append(f"**Overall: {'FAIL (' + ', '.join(failed) + ')' if failed else 'PASS'}**\n")

    L.append("## Headline numbers\n")
    L.append(f"- N_A (independent fault scenarios, Part A): **{N_A}**")
    L.append(f"- N_B (independent runtime scenarios, Part B): **{N_B}**")
    L.append(f"- N_B,state (states evaluated, initial + post-event): **{N_Bs}**")
    L.append(f"- N_B,event (effective post-event transitions): **{N_Be}**")
    L.append(f"- Part A: {a_dis} verdict disagreements, {a_f_mis} instances with a "
             f"forwarding mismatch, {a_wit} witness-replay failures, {a_inv} "
             f"invariant failures over N_A = {N_A}.")
    L.append(f"- Part B: {b_dis} verdict disagreements, {b_f_mis} states with a "
             f"forwarding mismatch, {b_wit} witness-replay failures, {b_loc} "
             f"locality failures, {b_inv} invariant failures over N_B,state = {N_Bs} "
             f"(N_B = {N_B} independent scenarios).")
    if not (a_dis or a_f_mis or a_wit or a_inv):
        L.append(f"- Optional confidence statement (rule of three, 95%): Part A "
                 f"disagreement rate < {upper95_zero(N_A)} per independent scenario.")
    if not (b_dis or b_f_mis or b_wit or b_loc or b_inv):
        L.append(f"- Optional confidence statement (rule of three, 95%): Part B "
                 f"failure rate < {upper95_zero(N_B)} per independent scenario "
                 f"(based on N_B, not on the correlated N_B,state).")
    L.append("")

    L.append("## Part A --- per fault class\n")
    L.append("| Fault class | Instances | Oracle-confirmed violations | DSRVM detections "
             "| Verdict disagreements | f mismatches (clean/mut) | Static-topology variant missed |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    tex_rows = []
    tot = Counter()
    for k in [c for c in CLASS_ORDER if c in cls and cls[c]]:
        c = cls[k]
        n = c["instances"]
        dis = n - c["agree"]
        fm = (n - c["f_ok_clean"]) + (n - c["f_ok_mut"])
        L.append(f"| {k} | {n} | {c['oracle_invalid']} | {c['dsrvm_invalid']} "
                 f"| {dis} | {fm} | {c['static_missed']} |")
        tex_rows.append(f"{CLASS_TEX.get(k, k)} & {n} & {c['oracle_invalid']} & "
                        f"{c['dsrvm_invalid']} & {dis} & {c['static_missed']} \\\\")
        tot.update({"n": n, "o": c["oracle_invalid"], "d": c["dsrvm_invalid"],
                    "dis": dis, "sm": c["static_missed"]})
    L.append(f"| **total** | {tot['n']} | {tot['o']} | {tot['d']} | {tot['dis']} | | {tot['sm']} |")
    L.append("")
    if cov.get("rules"):
        L.append(f"Fragment actually exercised (Part A, mutated states): "
                 f"{cov['rules']} non-table-miss rules, "
                 f"{100*cov['rules_dnf']/cov['rules']:.0f}% with extra OR-ed match cubes, "
                 f"{100*cov['rules_rewrite']/cov['rules']:.0f}% with a non-identity rewrite.")
    s_sum = sum(c["S_size_sum"] for c in cls.values())
    s_raw = sum(c["S_raw_size_sum"] for c in cls.values())
    if s_raw:
        L.append(f"Source set: on average {100*s_sum/s_raw:.0f}% of the ingress "
                 f"headers are kept in S (headers whose clean trace is a single "
                 f"hop are excluded so that the clean state satisfies the intent).")
    L.append("")

    L.append("## Part B --- runtime transitions\n")
    L.append(f"- Verdicts over all states: {dict(b_verd)}")
    L.append(f"- Intent kinds: {dict(b_intents)}")
    L.append(f"- Event kinds: {dict(b_events)}")
    L.append("")

    L.append("## Direct table-miss test\n")
    L.append(f"- {'PASS' if tm_pass else 'FAIL' if tm else 'not run'}")
    L.append("")
    if ovs is not None:
        L.append("## OVS cross-check (supplementary)\n")
        if ovs.get("skipped"):
            L.append(f"- skipped: {ovs.get('reason')}")
        else:
            L.append(f"- scenarios: {ovs['n_scenarios']}, packets compared: "
                     f"{ovs['n_packets']}, mismatches: {ovs['n_mismatch']}")
        L.append("")
    if selftest is not None:
        L.append("## Harness self-test (injected DSRVM bugs)\n")
        L.append(f"- detected {selftest['n_detected']}/{selftest['n_mutants']} injected bugs")
        L.append("")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(L))

    tex = ["\\begin{table}[t]", "\t\\centering",
           "\t\\caption{Experiment 1, Part A: per fault class}",
           "\t\\label{tab:exp1-partA}", "\t\\footnotesize",
           "\t\\begin{tabular}{lrrrrr}", "\t\t\\toprule",
           "\t\tClass & Inst. & Oracle viol. & DSRVM det. & Disagr. & Static missed \\\\",
           "\t\t\\midrule"]
    tex += ["\t\t" + r for r in tex_rows]
    tex += ["\t\t\\midrule",
            f"\t\tTotal & {tot['n']} & {tot['o']} & {tot['d']} & {tot['dis']} & {tot['sm']} \\\\",
            "\t\t\\bottomrule", "\t\\end{tabular}", "\\end{table}"]
    (args.out.parent / "table_partA.tex").write_text("\n".join(tex) + "\n")

    print("\n".join(L))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
