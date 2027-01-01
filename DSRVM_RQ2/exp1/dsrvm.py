"""DSRVM verification path (Section 2 of the paper).

Everything here works on Boolean polynomials over F2 (common.Poly) and on the
finite state space X = F2^b x D_sink.  Nothing in this module may be imported
by oracle.py.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from common import (
    Context, Poly, Rule, Snapshot, Intent, Verdict, DROP,
    lits_to_poly, rewrite_spec_to_poly, bool_expr_to_poly,
)


# ----------------------------------------------------------------------
# Match polynomials and effective matches.
# ----------------------------------------------------------------------
def poly_or(a: Poly, b: Poly) -> Poly:
    """Boolean OR over F2:  a v b = a + b + ab."""
    return a + b + a * b


def match_poly(r: Rule) -> Poly:
    """Compile a general Boolean predicate or legacy DNF cubes."""
    if r.match_expr is not None:
        return bool_expr_to_poly(r.match_expr)
    cubes = r.cubes()
    m = lits_to_poly(cubes[0])
    for c in cubes[1:]:
        m = poly_or(m, lits_to_poly(c))
    return m


def rule_match_poly(ctx: Context, r: Rule) -> Poly:
    return ctx.chi_device_poly(r.device, offset=0) * match_poly(r)


def effective_matches(ctx: Context, snap: Snapshot) -> Dict[int, Poly]:
    """M_r^eff = M_r * prod_{s above r on the same device} (1 + M_s)."""
    by_dev: Dict[int, List[Rule]] = {}
    for r in snap.rules:
        by_dev.setdefault(r.device, []).append(r)

    out: Dict[int, Poly] = {}
    for v, rs in by_dev.items():
        ordered = sorted(rs, key=lambda r: (-r.priority, r.rid))
        full = [rule_match_poly(ctx, r) for r in ordered]
        for i, r in enumerate(ordered):
            eff = full[i]
            for j in range(i):
                eff = eff * full[j].plus_one()
            out[r.rid] = eff
    return out


# ----------------------------------------------------------------------
# Forwarding function and transition relation.
# ----------------------------------------------------------------------
def eval_bool_expr(expr, header: int, b: int) -> int:
    """Direct evaluator, separate from the polynomial compiler."""
    if isinstance(expr, bool): return int(expr)
    if isinstance(expr, int):
        if expr not in (0, 1): raise ValueError(f"Boolean constants must be 0 or 1: {expr}")
        return expr
    if not isinstance(expr, (tuple, list)) or not expr:
        raise ValueError(f"invalid Boolean expression: {expr!r}")
    op, *args = expr
    if op == "const" and len(args) == 1 and args[0] in (0, 1, False, True):
        return int(args[0])
    if op in ("bit", "var") and len(args) == 1:
        i = args[0]
        if not isinstance(i, int) or not 0 <= i < b:
            raise ValueError(f"bit index out of range: {i!r}")
        return (header >> i) & 1
    if op == "not" and len(args) == 1:
        child = ("bit", args[0]) if isinstance(args[0], int) else args[0]
        return 1 - eval_bool_expr(child, header, b)
    if op in ("and", "or", "xor") and len(args) >= 2:
        vals = [eval_bool_expr(x, header, b) for x in args]
        if op == "and": return int(all(vals))
        if op == "or": return int(any(vals))
        out = 0
        for val in vals: out ^= val
        return out
    if op == "ite" and len(args) == 3:
        branch = args[1] if eval_bool_expr(args[0], header, b) else args[2]
        return eval_bool_expr(branch, header, b)
    raise ValueError(f"unsupported Boolean expression: {expr!r}")


def action_of(ctx: Context, snap: Snapshot, r: Rule, z: Tuple[int, int]):
    h, _ = z
    succ_dev = snap.link.get((r.device, r.port), ctx.sink)
    succ_h = 0
    for i, expr in enumerate(r.rewrite):
        if eval_bool_expr(expr, h, ctx.b):
            succ_h |= (1 << i)
    return ((succ_h, succ_dev), r.port)


def forwarding_monolithic(ctx: Context, snap: Snapshot,
                          eff: Optional[Dict[int, Poly]] = None
                          ) -> Dict[Tuple[int, int], Tuple[Tuple[int, int], int]]:
    if eff is None:
        eff = effective_matches(ctx, snap)
    rules = sorted(snap.rules, key=lambda r: (-r.priority, r.rid))
    f: Dict[Tuple[int, int], Tuple[Tuple[int, int], int]] = {}
    for z in ctx.all_states():
        vals = ctx.state_vals(z[0], z[1], offset=0)
        sel = None
        for r in rules:
            if eff[r.rid].eval(vals):
                sel = r
                break
        if sel is None:
            raise RuntimeError(f"no rule selected at z={z} (missing table-miss?)")
        f[z] = action_of(ctx, snap, sel, z)
    return f


def compile_device_fragment(ctx: Context, snap: Snapshot, device: int, eff=None):
    """Compile only the local rules and transition rows belonging to one device."""
    if device not in ctx.dsink:
        raise ValueError(f"unknown device index {device}")
    rules = tuple(snap.rules_of(device))
    local = Snapshot(rules=rules, link=dict(snap.link), physical=dict(snap.physical))
    local_eff = eff if eff is not None else effective_matches(ctx, local)
    ordered = sorted(rules, key=lambda r: (-r.priority, r.rid))
    fragment = {}
    for header in ctx.headers():
        z = (header, device)
        vals = ctx.state_vals(header, device, offset=0)
        active = [rule for rule in ordered if local_eff[rule.rid].eval(vals)]
        if len(active) != 1:
            raise RuntimeError(f"device {device}: expected one selected rule at {z}, got {len(active)}")
        fragment[z] = action_of(ctx, snap, active[0], z)
    return fragment


def compile_device_fragments(ctx: Context, snap: Snapshot, eff=None):
    return {v: compile_device_fragment(ctx, snap, v, eff=eff) for v in ctx.dsink}


def compose_device_fragments(ctx: Context, fragments):
    """Compose local maps after proving disjoint, exhaustive source-state domains."""
    if set(fragments) != set(ctx.dsink):
        raise ValueError("device fragments must cover exactly D_sink")
    composed = {}
    for device in ctx.dsink:
        for z, transition in fragments[device].items():
            if z[1] != device or z in composed:
                raise ValueError(f"invalid or overlapping device fragment at {z}")
            composed[z] = transition
    if set(composed) != set(ctx.all_states()):
        raise ValueError("device fragments do not cover the complete state space")
    return composed


def device_relation_fragments(ctx: Context, snap: Snapshot, eff=None):
    fragments = compile_device_fragments(ctx, snap, eff=eff)
    return {v: {(z, t[0], t[1]) for z, t in fragments[v].items()} for v in ctx.dsink}


def compose_device_relations(ctx: Context, relations):
    if set(relations) != set(ctx.dsink):
        raise ValueError("device relation fragments must cover D_sink")
    out, sources = set(), set()
    for device in ctx.dsink:
        for triple in relations[device]:
            z = triple[0]
            if z[1] != device or z in sources:
                raise ValueError(f"invalid or overlapping relation source {z}")
            sources.add(z)
            out.add(triple)
    if sources != set(ctx.all_states()):
        raise ValueError("composed device relations do not cover all states")
    return out


def forwarding_devicewise(ctx: Context, snap: Snapshot, eff=None):
    return compose_device_fragments(ctx, compile_device_fragments(ctx, snap, eff=eff))


def forwarding(ctx: Context, snap: Snapshot, eff=None):
    """Public forwarding path: independently compile each device, then compose."""
    return forwarding_devicewise(ctx, snap, eff=eff)


class DeviceVerifier:
    """In-process device decomposition with affected-device-only event recompilation."""
    def __init__(self, ctx: Context, snap: Snapshot):
        self.ctx, self.snapshot = ctx, snap
        self.fragments = compile_device_fragments(ctx, snap)
        self.recompiled_fragments = len(self.fragments)
        self.last_updated_device = None

    def forwarding(self):
        return compose_device_fragments(self.ctx, self.fragments)

    def update(self, nxt: Snapshot, event):
        kind = event[0]
        if kind in ("add", "remove"):
            device = event[1].device
        elif kind == "modify":
            device = event[1].device
        elif kind in ("link_down", "link_up"):
            device = event[1]
        else:
            raise ValueError(f"unsupported runtime event: {event!r}")
        if device not in self.ctx.dsink:
            raise ValueError(f"unknown device index {device}")
        self.fragments[device] = compile_device_fragment(self.ctx, nxt, device)
        self.snapshot = nxt
        self.last_updated_device = device
        self.recompiled_fragments += 1
        return 1


def relation(ctx: Context, snap: Snapshot, f=None):
    if f is None:
        f = forwarding(ctx, snap)
    return {(z, f[z][0], f[z][1]) for z in f}


# ----------------------------------------------------------------------
# Transition-relation polynomial Phi_t.
#
# phi_encoding() builds Phi_t as an explicit polynomial.  Its monomial count
# grows like 2^(b+m+q) per rule, so it is only usable for very small
# configurations (b <= 3) and is kept for cross-validation of phi_eval().
#
# phi_eval() evaluates exactly the same expression
#       Phi_t(w) = XOR_r  M_r^eff(z) * prod_i (1 + z'_i + h_r,i(z))
#                                    * prod_j (1 + z'_dev,j + c_j)
#                                    * prod_k (1 + o_k + p_k)
# at a point w without ever expanding it.  Evaluating a polynomial given as a
# sum of products factor by factor is the same ring computation as expanding
# first and evaluating afterwards.
# ----------------------------------------------------------------------
def _rule_encoding_parts(ctx: Context, snap: Snapshot, r: Rule):
    succ_dev = snap.link.get((r.device, r.port), ctx.sink)
    return (rewrite_spec_to_poly(r.rewrite),
            ctx.dev_code[succ_dev],
            ctx.port_code[r.port])


def phi_encoding(ctx: Context, snap: Snapshot, eff=None) -> Poly:
    if eff is None:
        eff = effective_matches(ctx, snap)
    total = Poly.zero()
    for r in snap.rules:
        rewrite_polys, succ_dev_bits, port_bits = _rule_encoding_parts(ctx, snap, r)

        ind = Poly.one()
        for i in range(ctx.b):
            zv = Poly.var(ctx.X_vars + i)
            ind = ind * (zv.plus_one() + rewrite_polys[i])
        for i in range(ctx.m):
            zv = Poly.var(ctx.X_vars + ctx.b + i)
            ind = ind * (zv.plus_one() + Poly.const(succ_dev_bits[i]))
        for j in range(ctx.q):
            zv = Poly.var(2 * ctx.X_vars + j)
            ind = ind * (zv.plus_one() + Poly.const(port_bits[j]))

        total = total + eff[r.rid] * ind
    return total


class PhiEvaluator:
    """Pointwise evaluator of Phi_t for one snapshot (precomputes rule parts)."""

    def __init__(self, ctx: Context, snap: Snapshot, eff=None):
        self.ctx = ctx
        self.snap = snap
        self.eff = eff if eff is not None else effective_matches(ctx, snap)
        self.parts = {r.rid: _rule_encoding_parts(ctx, snap, r) for r in snap.rules}

    def active_rules(self, z_vals: Dict[int, int]) -> List[Rule]:
        """Rules whose effective match is 1 at the source state z."""
        return [r for r in self.snap.rules if self.eff[r.rid].eval(z_vals)]

    def indicator(self, r: Rule, z_vals, z_succ, port) -> int:
        """prod of the three indicator blocks for rule r at (z, z', o)."""
        ctx = self.ctx
        rewrite_polys, dev_bits, port_bits = self.parts[r.rid]
        for i in range(ctx.b):
            want = rewrite_polys[i].eval(z_vals)
            if ((z_succ[0] >> i) & 1) != want:
                return 0
        succ_code = ctx.dev_code[z_succ[1]]
        for i in range(ctx.m):
            if succ_code[i] != dev_bits[i]:
                return 0
        pcode = ctx.port_code[port]
        for j in range(ctx.q):
            if pcode[j] != port_bits[j]:
                return 0
        return 1

    def eval(self, z, z_succ, port) -> int:
        z_vals = self.ctx.state_vals(z[0], z[1], offset=0)
        total = 0
        for r in self.active_rules(z_vals):
            total ^= self.indicator(r, z_vals, z_succ, port)
        return total & 1


def phi_eval(ctx: Context, snap: Snapshot, z, z_succ, port, eff=None) -> int:
    return PhiEvaluator(ctx, snap, eff).eval(z, z_succ, port)


# ----------------------------------------------------------------------
# Verification (local + trace conditions).
# ----------------------------------------------------------------------
def check_local(ctx: Context, snap: Snapshot, intent: Intent,
                eff=None) -> Optional[Verdict]:
    if eff is None:
        eff = effective_matches(ctx, snap)
    if not intent.Ctr:
        return None
    for r in snap.rules:
        support = []
        for z in ctx.all_states():
            vals = ctx.state_vals(z[0], z[1], offset=0)
            if eff[r.rid].eval(vals):
                support.append(z)
        if not support:
            continue
        for g in intent.Ctr:
            for z in support:
                z_succ, port = action_of(ctx, snap, r, z)
                if g.violated(z, z_succ, port):
                    return Verdict(
                        valid=False, kind="loc", rule_id=r.rid, state=z,
                        message=f"local violation of {g.label()} by rule {r.rid}",
                    )
    return None


def trace_of(ctx: Context, f, z0, T) -> Tuple[Tuple, Tuple, str]:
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
        z_succ, port = f[z]
        ports.append(port)
        z = z_succ
        states.append(z)
    return tuple(states), tuple(ports), outcome


def trace_word(ctx: Context, states, outcome) -> tuple:
    return tuple(s[1] for s in states) + (outcome,)


def check_traces(ctx: Context, snap: Snapshot, intent: Intent,
                 f=None) -> Optional[Verdict]:
    if f is None:
        f = forwarding(ctx, snap)
    for z0 in intent.S:
        states, ports, outcome = trace_of(ctx, f, z0, intent.T)
        word = trace_word(ctx, states, outcome)
        if not intent.trace_pred(word):
            return Verdict(
                valid=False, kind="tr", state=z0,
                trace=(states, ports, outcome),
                message=f"trace violation from {z0}: outcome={outcome}",
            )
    return None


def verify(ctx: Context, snap: Snapshot, intent: Intent) -> Verdict:
    eff = effective_matches(ctx, snap)
    v = check_local(ctx, snap, intent, eff=eff)
    if v is not None: return v
    f = forwarding(ctx, snap, eff=eff)
    v = check_traces(ctx, snap, intent, f=f)
    if v is not None: return v
    return Verdict(valid=True)
