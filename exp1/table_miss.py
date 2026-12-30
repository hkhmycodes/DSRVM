"""Direct table-miss regression test (deterministic)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from common import (
    Context, Rule, Snapshot, Intent, DROP,
    identity_rewrite, with_table_miss, default_link, pred_reach,
)
import dsrvm
import oracle


def build_instance():
    b = 2
    devices = ["sw1", "sw2"]
    ports = [["a"], []]
    ctx = Context(b, devices, ports)
    port_sw1_a = ctx.port_of[(0, "a")]

    r1 = Rule(rid=1, device=0, match_lits=(),
              rewrite=identity_rewrite(b),
              port=port_sw1_a, priority=10)

    rules_clean = with_table_miss(ctx, (r1,))
    physical = {(0, port_sw1_a): 1}
    link = default_link(ctx, physical)
    snap_clean = Snapshot(rules=rules_clean, link=link, physical=dict(physical))

    S = tuple((h, 0) for h in range(1 << b))
    T = frozenset((h, 1) for h in range(1 << b))
    intent = Intent(Ctr=(), S=S, T=T, trace_pred=pred_reach(), label="reach_sw2")
    return ctx, snap_clean, intent


def run():
    ctx, snap_clean, intent = build_instance()

    v_clean_d = dsrvm.verify(ctx, snap_clean, intent)
    v_clean_o = oracle.verify(ctx, snap_clean, intent)

    snap_reduced = Snapshot(
        rules=with_table_miss(ctx, ()),
        link=dict(snap_clean.link),
        physical=dict(snap_clean.physical))

    v_removed_d = dsrvm.verify(ctx, snap_reduced, intent)
    v_removed_o = oracle.verify(ctx, snap_reduced, intent)

    # Pointwise: every source state must be dropped by the table-miss rule of
    # sw1 in BOTH implementations, to (same header, sink) through port DROP.
    f_d = dsrvm.forwarding(ctx, snap_reduced)
    f_o = oracle.forwarding_procedural(ctx, snap_reduced)
    all_dropped = all(f_d[z] == ((z[0], ctx.sink), DROP)
                      and f_o[z] == ((z[0], ctx.sink), DROP)
                      for z in intent.S)
    # Every violating trace is a drop from a source state (no trace is lost).
    drops = 0
    for z0 in intent.S:
        _, _, outcome = oracle.trace(ctx, snap_reduced, z0, intent.T)
        drops += int(outcome == "drop")

    # Totality ablation: without ANY table-miss rule the model is not total and
    # both implementations must refuse to answer instead of guessing.
    no_miss = Snapshot(rules=(), link=dict(snap_clean.link),
                       physical=dict(snap_clean.physical))
    raises = {}
    for name, fn in (("dsrvm", dsrvm.forwarding),
                     ("oracle", oracle.forwarding_procedural)):
        try:
            fn(ctx, no_miss)
            raises[name] = False
        except RuntimeError:
            raises[name] = True

    sample_z0 = (0, 0)
    states_d, ports_d, outcome_d = oracle.trace(ctx, snap_reduced, sample_z0,
                                                intent.T)
    dsrvm_trace_ok = (not v_removed_d.valid
                      and v_removed_d.kind == "tr"
                      and v_removed_d.trace[2] == "drop")

    return {
        "clean_dsrvm": str(v_clean_d), "clean_oracle": str(v_clean_o),
        "removed_dsrvm": str(v_removed_d), "removed_oracle": str(v_removed_o),
        "sample_trace": {
            "z0": list(sample_z0),
            "states": [list(s) for s in states_d],
            "outcome": outcome_d,
        },
        "all_sources_dropped_pointwise": all_dropped,
        "drop_traces": drops, "n_sources": len(intent.S),
        "no_table_miss_raises": raises,
        "pass": (v_clean_d.valid and v_clean_o.valid
                 and (not v_removed_d.valid) and (not v_removed_o.valid)
                 and dsrvm_trace_ok and all_dropped
                 and drops == len(intent.S) and all(raises.values())),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    out = run()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2))
    status = "PASS" if out["pass"] else "FAIL"
    print(f"[Table-miss] {status}  clean={out['clean_dsrvm']} "
          f"removed={out['removed_dsrvm']} "
          f"drops={out['drop_traces']}/{out['n_sources']}")
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())


