"""Independent hop-by-hop packet simulator.

Shares no algorithm code with dsrvm.py: no Poly, no effective matches, no
DSRVM relation builder.  Selects the highest-priority matching rule
procedurally, applies its action bit by bit, and consults Lambda.

Shared with the DSRVM side (data definitions only, no algorithms): the Rule /
Snapshot / Intent containers, the Context encoding of ports and devices, and
the transition-local constraint objects' `violated()` predicates.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from common import Context, Snapshot, Intent, Verdict, Rule, DROP


def _cube_matches(lits, header: int) -> bool:
    for bit, val in lits:
        if ((header >> bit) & 1) != val:
            return False
    return True


def _matches(r: Rule, header: int) -> bool:
    """Procedural match: some cube of the rule is satisfied by the header."""
    for cube in r.cubes():
        if _cube_matches(cube, header):
            return True
    return False


def _apply_rewrite(r: Rule, header: int, b: int) -> int:
    out = 0
    for i, expr in enumerate(r.rewrite):
        kind = expr[0]
        if kind == "const": bit = expr[1]
        elif kind == "var": bit = (header >> expr[1]) & 1
        elif kind == "not": bit = 1 - ((header >> expr[1]) & 1)
        else: raise ValueError(expr)
        if bit: out |= (1 << i)
    return out


def select_rule(snap: Snapshot, header: int, device: int) -> Optional[Rule]:
    best = None
    for r in snap.rules:
        if r.device != device: continue
        if not _matches(r, header): continue
        # Highest priority wins; equal priorities: the LOWER rule id wins
        # (the fixed tie-breaker of the model; dsrvm.effective_matches orders
        # rules by (-priority, rid) to the same effect).
        if best is None or (r.priority, -r.rid) > (best.priority, -best.rid):
            best = r
    return best


def step(ctx: Context, snap: Snapshot, z: Tuple[int, int]):
    header, device = z
    r = select_rule(snap, header, device)
    if r is None:
        raise RuntimeError(f"oracle: no matching rule at z={z} "
                           f"(table-miss missing for device {device})")
    succ_dev = snap.link.get((r.device, r.port), ctx.sink)
    succ_header = _apply_rewrite(r, header, ctx.b)
    return ((succ_header, succ_dev), r.port, r)


def trace(ctx: Context, snap: Snapshot, z0, T):
    states = [z0]
    ports: List[int] = []
    seen = set()
    z = z0
    while True:
        if z in T:
            outcome = "reach"; break
        if z[1] == ctx.sink:
            outcome = "drop"; break
        if z in seen:
            outcome = "loop"; break
        seen.add(z)
        z_succ, port, _ = step(ctx, snap, z)
        ports.append(port)
        z = z_succ
        states.append(z)
    return tuple(states), tuple(ports), outcome


def terminal_trace(ctx: Context, snap: Snapshot, z0):
    """Natural terminal trace: stops only at the sink or at a repeated state."""
    states = [z0]
    ports: List[int] = []
    seen = set()
    z = z0
    while True:
        if z[1] == ctx.sink:
            outcome = "drop"; break
        if z in seen:
            outcome = "loop"; break
        seen.add(z)
        z_succ, port, _ = step(ctx, snap, z)
        ports.append(port)
        z = z_succ
        states.append(z)
    return tuple(states), tuple(ports), outcome


def check_local(ctx: Context, snap: Snapshot, intent: Intent):
    for z in ctx.all_states():
        z_succ, port, r = step(ctx, snap, z)
        for g in intent.Ctr:
            if g.violated(z, z_succ, port):
                return Verdict(valid=False, kind="loc", rule_id=r.rid, state=z,
                               message=f"oracle: {g.label()} violated by rule {r.rid}")
    return None


def trace_accepts_independent(intent: Intent, states, outcome: str) -> bool:
    """Reference trace-monitor evaluator, deliberately separate from dfa.py.

    It reads the declared DFA table directly one symbol at a time. This keeps
    the procedural reference from calling the production DFA evaluator.
    """
    dfa = intent.trace_dfa
    if dfa is None:
        word = tuple(state[1] for state in states) + (outcome,)
        return bool(intent.trace_pred(word))

    if outcome not in ("reach", "drop", "loop"):
        raise ValueError("invalid terminal trace outcome {!r}".format(outcome))
    state = dfa.start_state
    for trace_state in states:
        if not isinstance(trace_state, (tuple, list)) or len(trace_state) < 2:
            raise ValueError("trace states must contain (header, device)")
        symbol = trace_state[1]
        if isinstance(symbol, bool) or not isinstance(symbol, int):
            raise ValueError("trace device symbols must be integer identifiers")
        if symbol not in dfa.alphabet:
            raise ValueError("device symbol {!r} is outside the DFA alphabet".format(
                symbol))
        state = dfa.transitions[(state, symbol)]

    if outcome not in dfa.alphabet:
        raise ValueError("terminal symbol {!r} is outside the DFA alphabet".format(
            outcome))
    state = dfa.transitions[(state, outcome)]
    return state in dfa.accepting_states


def check_traces(ctx: Context, snap: Snapshot, intent: Intent):
    for z0 in intent.S:
        states, ports, outcome = trace(ctx, snap, z0, intent.T)
        if not trace_accepts_independent(intent, states, outcome):
            return Verdict(valid=False, kind="tr", state=z0,
                           trace=(states, ports, outcome),
                           message=f"oracle: trace violation from {z0}")
    return None


def verify(ctx: Context, snap: Snapshot, intent: Intent) -> Verdict:
    v = check_local(ctx, snap, intent)
    if v is not None: return v
    v = check_traces(ctx, snap, intent)
    if v is not None: return v
    return Verdict(valid=True)


def unrolled_devices(ctx: Context, snap: Snapshot, z0, max_hops: int):
    """Devices visited by hop-by-hop forwarding from z0, for at most max_hops
    hops, WITHOUT stopping at repeated states (a loop is unrolled).  Used by the
    OVS cross-check, whose traces are cut by a translation-depth limit instead
    of a repeated-state test.  Returns (devices, headers, ended_in_sink) where
    devices[i]/headers[i] describe the state before hop i."""
    z = z0
    devices, headers = [z[1]], [z[0]]
    for _ in range(max_hops):
        if z[1] == ctx.sink:
            return devices[:-1], headers[:-1], True
        z_succ, _, _ = step(ctx, snap, z)
        z = z_succ
        devices.append(z[1]); headers.append(z[0])
    return devices, headers, False


def forwarding_procedural(ctx: Context, snap: Snapshot):
    f = {}
    for z in ctx.all_states():
        z_succ, port, _ = step(ctx, snap, z)
        f[z] = (z_succ, port)
    return f


