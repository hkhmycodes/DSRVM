"""Checks shared by Part A and Part B."""
from __future__ import annotations

from typing import List, Tuple

import dsrvm
import oracle
from common import Context, Snapshot, Intent, Verdict


def forwarding_mismatches(ctx: Context, snap: Snapshot):
    """Pointwise comparison of f_DSRVM and f_oracle over all of X.

    Returns (f_dsrvm, mismatched_states, witness_records)."""
    f_d = dsrvm.forwarding(ctx, snap)
    f_o = oracle.forwarding_procedural(ctx, snap)
    bad = [z for z in ctx.all_states() if f_d[z] != f_o[z]]
    wit = [{"z": z, "dsrvm": f_d[z], "oracle": f_o[z]} for z in bad[:3]]
    return f_d, bad, wit


def replay_witness(ctx: Context, snap: Snapshot, intent: Intent,
                   verdict: Verdict) -> bool:
    """Replay a DSRVM violation witness in the oracle.

    local witness (r, z): the oracle must select rule r at z and the resulting
    transition must violate a transition-local constraint.
    trace witness: the oracle must reproduce the identical state sequence and
    outcome, and the trace predicate must reject the resulting word.
    A VALID verdict has nothing to replay (returns True)."""
    if verdict.valid:
        return True
    if verdict.kind == "loc":
        z = verdict.state
        z_succ, port, r_sel = oracle.step(ctx, snap, z)
        return (r_sel.rid == verdict.rule_id
                and any(g.violated(z, z_succ, port) for g in intent.Ctr))
    if verdict.kind == "tr":
        states, ports, outcome = verdict.trace
        o_states, o_ports, o_outcome = oracle.trace(ctx, snap, verdict.state,
                                                    intent.T)
        if not (tuple(o_states) == tuple(states) and o_outcome == outcome
                and tuple(o_ports) == tuple(ports)):
            return False
        word = tuple(s[1] for s in o_states) + (o_outcome,)
        return not intent.trace_pred(word)
    return False


def compare_verdicts(v_d: Verdict, v_o: Verdict) -> str:
    """'' if the verdicts agree, else a short reason.

    Both sides check the local conditions before the trace conditions, so for
    an INVALID pair the violation kind must agree as well."""
    if v_d.valid != v_o.valid:
        return "validity"
    if not v_d.valid and v_d.kind != v_o.kind:
        return "kind"
    return ""


def decomposition_mismatches(ctx: Context, snap: Snapshot):
    """Compare global compilation with local device relation composition."""
    mono = dsrvm.forwarding_monolithic(ctx, snap)
    fragments = dsrvm.compile_device_fragments(ctx, snap)
    composed = dsrvm.compose_device_fragments(ctx, fragments)
    bad = [z for z in ctx.all_states() if mono.get(z) != composed.get(z)]
    rel_parts = {v: {(z, t[0], t[1]) for z, t in fragments[v].items()}
                 for v in ctx.dsink}
    rel_bad = dsrvm.compose_device_relations(ctx, rel_parts) != {
        (z, mono[z][0], mono[z][1]) for z in mono}
    return bad, rel_bad
