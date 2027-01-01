"""Part B: runtime-transition tests.

* Exactly `--scenarios` accepted scenarios, each starting from a clean state
  (valid for a randomly chosen intent kind, checked with the oracle only).
* Exactly `--events` state-changing events per accepted scenario.
* The initial state is compared like every other state: a DSRVM/oracle
  disagreement there is RECORDED, never used to reject the scenario (rejecting
  on the quantity under test would hide exactly the bugs being looked for).
* After every event: pointwise f equality, verdict agreement, witness replay,
  update-locality (Prop. update) and the model invariants.
"""
from __future__ import annotations

import argparse
import json
import random
from collections import Counter
from pathlib import Path

import checks
import dsrvm
import oracle
import generator
import invariants


def run(args):
    rng = random.Random(args.seed)

    accepted_scenarios = 0
    attempts = 0
    max_attempts = args.scenarios * 100

    n_states = 0          # states evaluated: initial + post-event
    n_events = 0          # effective events applied
    disagreements = []
    f_mismatches = []
    locality_failures = []
    invariant_failures = []
    witness_failures = []
    decomposition_failures = []
    incremental_failures = []
    device_fragment_rebuilds = 0
    verdict_hist = Counter()
    intent_hist = Counter()
    event_hist = Counter()

    def empty_rule_coverage():
        return {
            "rules": 0,
            "general_match_ast_rules": 0,
            "general_rewrite_rules": 0,
            "general_rewrite_output_bits": 0,
            "rewrite_output_bits": 0,
        }

    dynamic_coverage = {
        "added": empty_rule_coverage(),
        "modified": empty_rule_coverage(),
        "removed": empty_rule_coverage(),
        "modified_fields": {
            "match": 0,
            "match_to_general_ast": 0,
            "rewrite": 0,
            "rewrite_to_general_ast": 0,
        },
    }

    def record_rule_version(bucket, rule):
        general_bits = generator.general_rewrite_output_bits(rule)
        bucket["rules"] += 1
        bucket["general_match_ast_rules"] += int(rule.match_expr is not None)
        bucket["general_rewrite_rules"] += int(general_bits > 0)
        bucket["general_rewrite_output_bits"] += general_bits
        bucket["rewrite_output_bits"] += len(rule.rewrite)

    def record_dynamic_rule_event(event):
        kind = event[0]
        if kind == "add":
            record_rule_version(dynamic_coverage["added"], event[1])
        elif kind == "modify":
            old_rule, new_rule = event[1], event[2]
            record_rule_version(dynamic_coverage["modified"], new_rule)

            old_match = (old_rule.match_lits, old_rule.match_alt,
                         old_rule.match_expr)
            new_match = (new_rule.match_lits, new_rule.match_alt,
                         new_rule.match_expr)
            if old_match != new_match:
                dynamic_coverage["modified_fields"]["match"] += 1
                if new_rule.match_expr is not None:
                    dynamic_coverage["modified_fields"]["match_to_general_ast"] += 1

            if old_rule.rewrite != new_rule.rewrite:
                dynamic_coverage["modified_fields"]["rewrite"] += 1
                if generator.rule_has_general_rewrite(new_rule):
                    dynamic_coverage["modified_fields"]["rewrite_to_general_ast"] += 1
        elif kind == "remove":
            record_rule_version(dynamic_coverage["removed"], event[1])

    device_verifier = None

    def evaluate(ctx, snap, intent, s, step, event_label):
        """Compare DSRVM and oracle on one state; returns f_dsrvm."""
        nonlocal n_states
        f_d, bad, wit = checks.forwarding_mismatches(ctx, snap)
        bad_dec, rel_bad = checks.decomposition_mismatches(ctx, snap)
        if bad_dec or rel_bad:
            decomposition_failures.append({"scenario": s, "step": step,
                "event": event_label, "n_state_mismatches": len(bad_dec),
                "relation_mismatch": rel_bad})
        f_inc = device_verifier.forwarding()
        inc_bad = [z for z in ctx.all_states() if f_inc.get(z) != f_d.get(z)]
        if inc_bad:
            incremental_failures.append({"scenario": s, "step": step,
                "event": event_label, "n_state_mismatches": len(inc_bad)})
        if bad:
            f_mismatches.append({"scenario": s, "step": step,
                                 "event": event_label, "n_states": len(bad),
                                 "witness": wit})
        v_d = dsrvm.verify(ctx, snap, intent)
        v_o = oracle.verify(ctx, snap, intent)
        verdict_hist["VALID" if v_d.valid else "INVALID"] += 1
        why = checks.compare_verdicts(v_d, v_o)
        if why:
            disagreements.append({"scenario": s, "step": step,
                                  "event": event_label, "why": why,
                                  "dsrvm": str(v_d), "oracle": str(v_o)})
        if not checks.replay_witness(ctx, snap, intent, v_d):
            witness_failures.append({"scenario": s, "step": step,
                                     "event": event_label, "dsrvm": str(v_d)})
        if not args.no_invariants:
            eff = dsrvm.effective_matches(ctx, snap)
            fails = (invariants.check_disjointness(ctx, snap, eff=eff)
                     + invariants.check_sum_is_chi(ctx, snap, eff=eff)
                     + invariants.check_encoding(ctx, snap, eff=eff, f=f_d))
            if fails:
                invariant_failures.append({"scenario": s, "step": step,
                                           "event": event_label,
                                           "failures": fails[:3]})
        n_states += 1
        return f_d

    while accepted_scenarios < args.scenarios:
        if attempts >= max_attempts:
            raise RuntimeError(
                f"could not build {args.scenarios} valid scenarios within "
                f"{max_attempts} attempts (accepted={accepted_scenarios})")
        attempts += 1

        b = rng.choice([4, 6, 8])
        n_dev = rng.randint(3, 10)
        ctx, link, physical = generator.random_topology(rng, b, n_dev)
        rules = generator.random_rules(rng, ctx, per_device=3)
        snap = generator.snapshot(ctx, rules, link, physical)
        next_rid = max(r.rid for r in snap.rules) + 1

        # The intent is accepted on the strength of the ORACLE alone.
        intent = generator.random_intent(rng, ctx, snap, ingress=args.ingress)
        if intent is None: continue

        accepted_scenarios += 1
        s = accepted_scenarios
        intent_hist[intent.label.split("(")[0]] += 1

        device_verifier = dsrvm.DeviceVerifier(ctx, snap)
        device_fragment_rebuilds += len(ctx.dsink)
        f_prev = evaluate(ctx, snap, intent, s, 0, "initial")

        applied = 0
        step_guard = 0
        max_step_guard = args.events * 200

        while applied < args.events:
            step_guard += 1
            if step_guard > max_step_guard:
                raise RuntimeError(
                    f"scenario {s}: could not apply {args.events} effective "
                    f"events within {max_step_guard} tries")
            ev = generator.random_effective_event(rng, ctx, snap, next_rid)
            if ev is None: continue
            event, nxt = ev
            if (nxt.rules == snap.rules and nxt.link == snap.link
                    and nxt.physical == snap.physical):
                continue
            if event[0] == "add": next_rid += 1
            applied += 1
            event_hist[event[0]] += 1
            record_dynamic_rule_event(event)
            label = str(event)

            # update locality needs the previous and the next forwarding table
            eff_prev = dsrvm.effective_matches(ctx, snap)
            eff_next = dsrvm.effective_matches(ctx, nxt)
            U = invariants.safe_set_for(ctx, snap, nxt, event, f_prev=f_prev,
                                        eff_prev=eff_prev, eff_next=eff_next)
            device_fragment_rebuilds += device_verifier.update(nxt, event)
            f_next = evaluate(ctx, nxt, intent, s, applied, label)
            fails = invariants.check_update_locality(
                ctx, snap, nxt, event, U, f_prev=f_prev, f_next=f_next)
            if fails:
                locality_failures.append({"scenario": s, "step": applied,
                                          "event": label, "failures": fails[:3]})

            snap, f_prev = nxt, f_next
            n_events += 1

    return {
        "part": "B", "seed": args.seed,
        "profile": {"dnf_prob": generator.PROFILE.dnf_prob,
                    "rewrite_prob": generator.PROFILE.rewrite_prob,
                    "general_match_prob": generator.PROFILE.general_match_prob,
                    "general_rewrite_prob": generator.PROFILE.general_rewrite_prob},
        "n_scenarios": accepted_scenarios, "n_attempts": attempts,
        "n_states": n_states, "n_events": n_events,
        "verdict_hist": dict(verdict_hist),
        "intent_hist": dict(intent_hist),
        "event_hist": dict(event_hist),
        "n_records_with_f_mismatch": len(f_mismatches),
        "disagreements": disagreements,
        "f_mismatches": f_mismatches,
        "locality_failures": locality_failures,
        "invariant_failures": invariant_failures,
        "witness_failures": witness_failures,
        "decomposition_failures": decomposition_failures,
        "incremental_failures": incremental_failures,
        "device_fragment_rebuilds": device_fragment_rebuilds,
        "dynamic_coverage": dynamic_coverage,
        "invariants_checked": not args.no_invariants,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--scenarios", type=int, default=50)
    ap.add_argument("--events", type=int, default=20)
    ap.add_argument("--ingress", type=int, default=1)
    ap.add_argument("--no-invariants", action="store_true")
    ap.add_argument("--out", type=Path, required=True)
    generator.add_cli_args(ap)
    args = ap.parse_args()
    generator.configure_from_args(args)

    out = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2))
    print(f"[Part B] seed={args.seed} scenarios={out['n_scenarios']} "
          f"states={out['n_states']} effective_events={out['n_events']} "
          f"f_mismatches={out['n_records_with_f_mismatch']} "
          f"verdict_disagreements={len(out['disagreements'])} "
          f"witness_failures={len(out['witness_failures'])} "
          f"locality_failures={len(out['locality_failures'])} "
          f"invariant_failures={len(out['invariant_failures'])}")
    dc = out["dynamic_coverage"]
    updated = dc["added"]["rules"] + dc["modified"]["rules"]
    general_match = (dc["added"]["general_match_ast_rules"]
                     + dc["modified"]["general_match_ast_rules"])
    general_rewrite_bits = (dc["added"]["general_rewrite_output_bits"]
                            + dc["modified"]["general_rewrite_output_bits"])
    rewrite_bits = (dc["added"]["rewrite_output_bits"]
                    + dc["modified"]["rewrite_output_bits"])
    print(f"[Part B] dynamic rule versions={updated} "
          f"general-match AST rules={general_match} "
          f"general-rewrite output bits={general_rewrite_bits}/{rewrite_bits}")
    bad = (out["disagreements"] or out["f_mismatches"] or out["locality_failures"]
           or out["invariant_failures"] or out["witness_failures"]
           or out["decomposition_failures"] or out["incremental_failures"])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
