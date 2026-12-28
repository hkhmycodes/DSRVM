"""DSRVM verification path (Section 2 of the paper).

Everything here works on Boolean polynomials over F2 (common.Poly) and on the
finite state space X = F2^b x D_sink.  Nothing in this module may be imported
by oracle.py.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

from common import (
    Context, Poly, Rule, Snapshot, Intent, Verdict, DROP,
    lits_to_poly, rewrite_spec_to_poly,
)


# ----------------------------------------------------------------------
# Match polynomials and effective matches.
# ----------------------------------------------------------------------
def poly_or(a: Poly, b: Poly) -> Poly:
    """Boolean OR over F2:  a v b = a + b + ab."""
    return a + b + a * b


def match_poly(r: Rule) -> Poly:
    """m_r : disjunction of the rule's conjunctive cubes (header variables only)."""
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
def action_of(ctx: Context, snap: Snapshot, r: Rule, z: Tuple[int, int]):
    h, _ = z
    succ_dev = snap.link.get((r.device, r.port), ctx.sink)
    succ_h = 0
    for i, expr in enumerate(r.rewrite):
        if expr[0] == "const": bit = expr[1]
        elif expr[0] == "var": bit = (h >> expr[1]) & 1
        elif expr[0] == "not": bit = 1 - ((h >> expr[1]) & 1)
        else: raise ValueError(expr)
        if bit: succ_h |= (1 << i)
    return ((succ_h, succ_dev), r.port)


def forwarding(ctx: Context, snap: Snapshot,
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
