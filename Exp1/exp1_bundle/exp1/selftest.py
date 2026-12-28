"""Harness self-test (mutation testing of Experiment 1 itself).

"Zero disagreements" is only evidence if the harness would have reported a
disagreement had DSRVM been wrong.  This script injects known bugs into the
DSRVM implementation (monkey-patching dsrvm.py in memory) and checks that
Part A / Part B / the invariants flag each of them.  It also runs the
unmodified implementation first, which must produce no alarm.

    python3 selftest.py --out results/selftest.json
"""
from __future__ import annotations

import argparse
import json
import sys
import types
from pathlib import Path

import common
import dsrvm
import generator
import invariants
import partA
import partB
from common import Poly, lits_to_poly


# ------------------------------------------------------------------ mutants
def m_ignore_priority():
    def eff(ctx, snap):
        by_dev = {}
        for r in snap.rules: by_dev.setdefault(r.device, []).append(r)
        out = {}
        for v, rs in by_dev.items():
            ordered = sorted(rs, key=lambda r: (r.is_table_miss, r.rid))
            full = [dsrvm.rule_match_poly(ctx, r) for r in ordered]
            for i, r in enumerate(ordered):
                e = full[i]
                for j in range(i): e = e * full[j].plus_one()
                out[r.rid] = e
        return out
    return {"effective_matches": eff}


def m_flip_tiebreak():
    def eff(ctx, snap):
        by_dev = {}
        for r in snap.rules: by_dev.setdefault(r.device, []).append(r)
        out = {}
        for v, rs in by_dev.items():
            ordered = sorted(rs, key=lambda r: (-r.priority, -r.rid))
            full = [dsrvm.rule_match_poly(ctx, r) for r in ordered]
            for i, r in enumerate(ordered):
                e = full[i]
                for j in range(i): e = e * full[j].plus_one()
                out[r.rid] = e
        return out
    return {"effective_matches": eff}


def m_no_shadowing():
    """Effective match = plain match (rules overlap)."""
    def eff(ctx, snap):
        return {r.rid: dsrvm.rule_match_poly(ctx, r) for r in snap.rules}
    return {"effective_matches": eff}


def m_first_cube_only():
    orig = dsrvm.match_poly
    def mp(r):
        return lits_to_poly(r.match_lits)
    return {"match_poly": mp}


def m_not_as_var():
    orig = dsrvm.action_of
    def action(ctx, snap, r, z):
        h, _ = z
        succ_dev = snap.link.get((r.device, r.port), ctx.sink)
        succ_h = 0
        for i, e in enumerate(r.rewrite):
            if e[0] == "const": bit = e[1]
            else: bit = (h >> e[1]) & 1          # 'not' treated as 'var'
            if bit: succ_h |= (1 << i)
        return ((succ_h, succ_dev), r.port)
    return {"action_of": action}


def m_physical_link():
    def action(ctx, snap, r, z):
        h, _ = z
        succ_dev = snap.physical.get((r.device, r.port), ctx.sink)   # ignores link state
        succ_h = 0
        for i, e in enumerate(r.rewrite):
            if e[0] == "const": bit = e[1]
            elif e[0] == "var": bit = (h >> e[1]) & 1
            else: bit = 1 - ((h >> e[1]) & 1)
            if bit: succ_h |= (1 << i)
        return ((succ_h, succ_dev), r.port)
    return {"action_of": action}


def m_miss_to_dev0():
    orig = dsrvm.action_of
    def action(ctx, snap, r, z):
        (succ, port) = orig(ctx, snap, r, z)
        if r.is_table_miss and z[1] != ctx.sink:
            return ((succ[0], 0), port)       # table-miss forwards to device 0
        return (succ, port)
    return {"action_of": action}


def m_loop_as_drop():
    orig = dsrvm.trace_of
    def trace_of(ctx, f, z0, T):
        states, ports, outcome = orig(ctx, f, z0, T)
        return states, ports, ("drop" if outcome == "loop" else outcome)
    return {"trace_of": trace_of}


def m_ignore_set_field_bit0():
    orig = dsrvm.action_of
    def action(ctx, snap, r, z):
        (succ, port) = orig(ctx, snap, r, z)
        return (((succ[0] & ~1) | (z[0] & 1), succ[1]), port)   # bit 0 never rewritten
    return {"action_of": action}


def m_phi_ignores_port():
    def indicator(self, r, z_vals, z_succ, port):
        ctx = self.ctx
        rewrite_polys, dev_bits, _ = self.parts[r.rid]
        for i in range(ctx.b):
            if ((z_succ[0] >> i) & 1) != rewrite_polys[i].eval(z_vals): return 0
        code = ctx.dev_code[z_succ[1]]
        return int(all(code[i] == dev_bits[i] for i in range(ctx.m)))
    return {"PhiEvaluator.indicator": indicator}


def m_local_first_rule_only():
    """Local check inspects only the first rule listed for each device."""
    def check_local(ctx, snap, intent, eff=None):
        if eff is None: eff = dsrvm.effective_matches(ctx, snap)
        seen = set()
        for r in snap.rules:
            if r.device in seen: continue
            seen.add(r.device)
            for z in ctx.all_states():
                if not eff[r.rid].eval(ctx.state_vals(z[0], z[1], offset=0)): continue
                z_succ, port = dsrvm.action_of(ctx, snap, r, z)
                for g in intent.Ctr:
                    if g.violated(z, z_succ, port):
                        return common.Verdict(valid=False, kind="loc", rule_id=r.rid,
                                              state=z, message="mutant")
        return None
    return {"check_local": check_local}


MUTANTS = {
    "ignore_priority": m_ignore_priority,
    "flip_tiebreak": m_flip_tiebreak,
    "no_shadowing (overlapping effective matches)": m_no_shadowing,
    "match_uses_first_cube_only": m_first_cube_only,
    "rewrite_not_treated_as_var": m_not_as_var,
    "forwarding_ignores_link_state": m_physical_link,
    "table_miss_forwards_to_device0": m_miss_to_dev0,
    "loop_reported_as_drop": m_loop_as_drop,
    "rewrite_bit0_ignored": m_ignore_set_field_bit0,
    "Phi_encoding_ignores_port": m_phi_ignores_port,
    "local_check_inspects_first_rule_per_device_only": m_local_first_rule_only,
}


def _apply(patch):
    saved = {}
    for name, fn in patch.items():
        if "." in name:
            cls, attr = name.split(".")
            holder = getattr(dsrvm, cls)
            saved[name] = (holder, attr, getattr(holder, attr))
            setattr(holder, attr, fn)
        else:
            saved[name] = (dsrvm, name, getattr(dsrvm, name))
            setattr(dsrvm, name, fn)
    return saved


def _restore(saved):
    for holder, attr, orig in saved.values():
        setattr(holder, attr, orig)


def alarms(args_a, args_b):
    """Run small Part A / Part B; return the list of alarm kinds raised."""
    got = []
    try:
        a = partA.run(args_a)
        if a["disagreements"]: got.append("A:verdict")
        if a["f_mismatches"]: got.append("A:forwarding")
        if a["invariant_failures"]: got.append("A:invariant")
        if a["n_witness_failures"]: got.append("A:witness")
    except Exception as e:                      # a crash is also a detection
        got.append(f"A:exception({type(e).__name__})")
    if got:
        return got
    try:
        b = partB.run(args_b)
        if b["disagreements"]: got.append("B:verdict")
        if b["f_mismatches"]: got.append("B:forwarding")
        if b["invariant_failures"]: got.append("B:invariant")
        if b["locality_failures"]: got.append("B:locality")
        if b["witness_failures"]: got.append("B:witness")
    except Exception as e:
        got.append(f"B:exception({type(e).__name__})")
    return got


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--per-class", type=int, default=3)
    ap.add_argument("--scenarios", type=int, default=6)
    ap.add_argument("--events", type=int, default=8)
    ap.add_argument("--only", default=None, help="run only mutants whose name contains this")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    generator.configure(dnf_prob=0.25, rewrite_prob=0.25)

    def ns_a():
        return types.SimpleNamespace(seed=args.seed, instances=None,
                                     per_class=args.per_class, ingress=1,
                                     max_attempts=40, no_invariants=False,
                                     exhaustive_max_states=200)
    def ns_b():
        return types.SimpleNamespace(seed=args.seed, scenarios=args.scenarios,
                                     events=args.events, ingress=1,
                                     no_invariants=False)

    results = {}
    base = alarms(ns_a(), ns_b())
    print(f"[selftest] unmodified DSRVM: {'no alarm (good)' if not base else 'ALARM ' + str(base)}",
          flush=True)
    results["_baseline_alarms"] = base

    n_det = 0
    for name, make in MUTANTS.items():
        if args.only and args.only not in name: continue
        saved = _apply(make())
        try:
            got = alarms(ns_a(), ns_b())
        finally:
            _restore(saved)
        results[name] = got
        n_det += bool(got)
        print(f"[selftest] {name:<46} -> {'DETECTED ' + ','.join(got) if got else 'MISSED'}",
              flush=True)

    summary = {"mutants": results, "n_mutants": len(results) - 1, "n_detected": n_det,
               "baseline_clean": not base,
               "all_detected": (n_det == len(results) - 1) and not base}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(summary, indent=2))
    print(f"[selftest] detected {n_det}/{len(results) - 1} injected bugs; "
          f"baseline {'clean' if not base else 'NOT clean'}")
    return 0 if summary["all_detected"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
