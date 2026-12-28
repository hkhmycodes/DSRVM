#!/usr/bin/env bash
# bootstrap_exp1.sh  (generated from the bundle; do not edit by hand)
#
# Creates the complete Experiment 1 directory tree and packages it as a zip.
# Usage:  chmod +x bootstrap_exp1.sh && ./bootstrap_exp1.sh [output_dir_name]
# Result: <output_dir_name>/exp1/  (runnable experiment)  and  <output_dir_name>/exp1_bundle.zip
set -euo pipefail

ROOT="${1:-exp1_bundle}"
rm -rf "$ROOT"
mkdir -p "$ROOT/exp1/supplementary"
cd "$ROOT/exp1"

# ---- requirements.txt
cat > requirements.txt <<'__EXP1_EOF_0__'
# Experiment 1 has no third-party Python dependencies (standard library only,
# Python >= 3.9).  The optional OVS cross-check needs Open vSwitch
# (ovs-vsctl, ovs-ofctl, ovs-appctl, ovs-vswitchd); Mininet is NOT required.
__EXP1_EOF_0__

# ---- common.py
cat > common.py <<'__EXP1_EOF_1__'
"""Shared specification types and encodings for Experiment 1.

Scope note: the model permits arbitrary Boolean-polynomial matches m_r and
general Boolean rewrites h_r.  The generator (generator.py) produces

  * matches that are a disjunction of conjunctive cubes (a single cube by
    default, extra cubes with probability --dnf-prob), i.e. arbitrary Boolean
    predicates in disjunctive normal form, and
  * per-bit rewrites drawn from {const, var, not}.

The oracle evaluates exactly that fragment procedurally.  Experiment 1 is a
validation of the DSRVM implementation on that fragment; see the report header.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Callable, Dict, FrozenSet, List, Sequence, Tuple

DROP = 0


# ----------------------------------------------------------------------
# Boolean polynomials over F2 with idempotent variables.
# ----------------------------------------------------------------------
class Poly:
    __slots__ = ("terms", "_masks")

    def __init__(self, monomials=()):
        s = set()
        for m in monomials:
            f = frozenset(m)
            if f in s:
                s.remove(f)
            else:
                s.add(f)
        self.terms = frozenset(s)
        self._masks = None

    @staticmethod
    def zero(): return Poly()

    @staticmethod
    def one(): return Poly([frozenset()])

    @staticmethod
    def const(c): return Poly.one() if (c & 1) else Poly.zero()

    @staticmethod
    def var(i): return Poly([{i}])

    def __add__(self, other):
        s = set(self.terms)
        for m in other.terms:
            if m in s: s.remove(m)
            else: s.add(m)
        return Poly(s)

    def __mul__(self, other):
        s = set()
        for a in self.terms:
            for b in other.terms:
                m = a | b
                if m in s: s.remove(m)
                else: s.add(m)
        return Poly(s)

    def plus_one(self): return self + Poly.one()

    def is_zero(self): return not self.terms

    def eval(self, vals: Dict[int, int]) -> int:
        """Value at a point.  A monomial is 1 iff all its variables are 1, which
        is a single bitmask test once the point is packed into an integer."""
        masks = self._masks
        if masks is None:
            masks = self._masks = tuple(
                sum(1 << v for v in mono) for mono in self.terms)
        point = 0
        for k, x in vals.items():
            if x: point |= 1 << k
        total = 0
        for m in masks:
            if point & m == m:
                total ^= 1
        return total

    def __eq__(self, other):
        return isinstance(other, Poly) and self.terms == other.terms

    def __hash__(self): return hash(self.terms)

    def __repr__(self):
        if not self.terms: return "0"
        parts = []
        for mono in sorted(self.terms, key=lambda m: (len(m), sorted(m))):
            parts.append("*".join(f"v{i}" for i in sorted(mono)) or "1")
        return " + ".join(parts)


def lits_to_poly(lits: Sequence[Tuple[int, int]]) -> Poly:
    p = Poly.one()
    for bit, val in lits:
        v = Poly.var(bit)
        p = p * (v if val else v.plus_one())
    return p


def rewrite_spec_to_poly(spec: Sequence[Tuple]) -> Tuple[Poly, ...]:
    out = []
    for e in spec:
        kind = e[0]
        if kind == "const": out.append(Poly.const(e[1]))
        elif kind == "var": out.append(Poly.var(e[1]))
        elif kind == "not": out.append(Poly.var(e[1]).plus_one())
        else: raise ValueError(f"unknown rewrite expression {e!r}")
    return tuple(out)


# ----------------------------------------------------------------------
# Encoding context.
# ----------------------------------------------------------------------
class Context:
    def __init__(self, b: int, devices: Sequence[str], ports: Sequence[Sequence[str]]):
        self.b = b
        self.devices = list(devices)
        self.n = len(self.devices)
        self.sink = self.n
        self.dsink = list(range(self.n + 1))

        self.m = 1
        while (1 << self.m) < self.n + 1:
            self.m += 1
        self.dev_code = {v: tuple((v >> i) & 1 for i in range(self.m))
                         for v in self.dsink}

        self.port_names: List[Tuple[int, str]] = []
        self.port_of: Dict[Tuple[int, str], int] = {}
        self.ports_of: Dict[int, List[int]] = {v: [] for v in range(self.n)}
        for v, names in enumerate(ports):
            for name in names:
                idx = len(self.port_names) + 1
                self.port_names.append((v, name))
                self.port_of[(v, name)] = idx
                self.ports_of[v].append(idx)
        self.tilde_O = len(self.port_names) + 1

        self.q = 1
        while (1 << self.q) < self.tilde_O:
            self.q += 1
        self.port_code = {p: tuple((p >> i) & 1 for i in range(self.q))
                          for p in range(self.tilde_O)}

        self.X_vars = b + self.m
        self.W_vars = 2 * self.X_vars + self.q

    def all_states(self):
        for h in range(1 << self.b):
            for v in self.dsink:
                yield (h, v)

    def headers(self):
        return range(1 << self.b)

    def state_vals(self, header: int, device: int, offset: int = 0) -> Dict[int, int]:
        vals = {}
        for i in range(self.b):
            vals[offset + i] = (header >> i) & 1
        for i, bit in enumerate(self.dev_code[device]):
            vals[offset + self.b + i] = bit
        return vals

    def chi_device_poly(self, device: int, offset: int = 0) -> Poly:
        p = Poly.one()
        for i, bit in enumerate(self.dev_code[device]):
            v = Poly.var(offset + self.b + i)
            p = p * (v if bit else v.plus_one())
        return p

    def dev_name(self, v: int) -> str:
        return "sink" if v == self.sink else self.devices[v]


# ----------------------------------------------------------------------
# Rules and snapshots.
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    rid: int
    device: int
    match_lits: Tuple[Tuple[int, int], ...]
    rewrite: Tuple[Tuple, ...]
    port: int
    priority: int
    is_table_miss: bool = False
    # Extra conjunctive cubes OR-ed with match_lits.  The rule matches header h
    # iff at least one of (match_lits, *match_alt) is satisfied by h.
    match_alt: Tuple[Tuple[Tuple[int, int], ...], ...] = ()

    def cubes(self) -> Tuple[Tuple[Tuple[int, int], ...], ...]:
        return (self.match_lits,) + tuple(self.match_alt)

    def is_conjunctive(self) -> bool:
        return not self.match_alt


def with_fields(r: Rule, **kw) -> Rule:
    """Copy of `r` with some fields replaced (keeps match_alt etc. intact)."""
    return replace(r, **kw)


@dataclass
class Snapshot:
    rules: Tuple[Rule, ...]
    link: Dict[Tuple[int, int], int]
    physical: Dict[Tuple[int, int], int] = field(default=None)

    def __post_init__(self):
        if self.physical is None:
            self.physical = dict(self.link)

    def rules_of(self, v: int) -> Tuple[Rule, ...]:
        return tuple(r for r in self.rules if r.device == v)


def identity_rewrite(b: int) -> Tuple[Tuple, ...]:
    return tuple(("var", i) for i in range(b))


def table_miss_rule(ctx: Context, v: int) -> Rule:
    return Rule(
        rid=-(v + 1),
        device=v,
        match_lits=(),
        rewrite=identity_rewrite(ctx.b),
        port=DROP,
        priority=-(10 ** 9),
        is_table_miss=True,
    )


def with_table_miss(ctx: Context, rules: Sequence[Rule]) -> Tuple[Rule, ...]:
    """Ensure every device in D_sink has exactly one table-miss rule.

    Fixed: the presence of a table-miss rule, not the presence of *any* rule,
    decides whether one is added for a device.  Idempotent under repeated
    calls on the same rule set.
    """
    have_miss = {r.device for r in rules if r.is_table_miss}
    extra = [table_miss_rule(ctx, v) for v in ctx.dsink if v not in have_miss]
    return tuple(rules) + tuple(extra)


def default_link(ctx: Context,
                 link: Dict[Tuple[int, int], int]) -> Dict[Tuple[int, int], int]:
    full: Dict[Tuple[int, int], int] = {}
    for v in ctx.dsink:
        for p in range(ctx.tilde_O):
            full[(v, p)] = ctx.sink
    full.update(link)
    for v in ctx.dsink:
        full[(v, DROP)] = ctx.sink
    return full


# ----------------------------------------------------------------------
# Transition-local constraints.
# ----------------------------------------------------------------------
class Constraint:
    def poly(self, ctx: Context) -> Poly: raise NotImplementedError
    def violated(self, z, z_succ, port) -> bool: raise NotImplementedError
    def label(self) -> str: raise NotImplementedError


class NotNextHop(Constraint):
    def __init__(self, dev: int): self.dev = dev
    def poly(self, ctx):
        return ctx.chi_device_poly(self.dev, offset=ctx.X_vars)
    def violated(self, z, z_succ, port): return z_succ[1] == self.dev
    def label(self): return f"not_next_hop(dev={self.dev})"


class NotPort(Constraint):
    def __init__(self, port: int): self.port = port
    def poly(self, ctx):
        p = Poly.one()
        for j, bit in enumerate(ctx.port_code[self.port]):
            v = Poly.var(2 * ctx.X_vars + j)
            p = p * (v if bit else v.plus_one())
        return p
    def violated(self, z, z_succ, port): return port == self.port
    def label(self): return f"not_port(port={self.port})"


class ForbidHeader(Constraint):
    def __init__(self, lits: Sequence[Tuple[int, int]]):
        self.lits = tuple(sorted(lits))
    def poly(self, ctx):
        p = Poly.one()
        for bit, val in self.lits:
            v = Poly.var(ctx.X_vars + bit)
            p = p * (v if val else v.plus_one())
        return p
    def violated(self, z, z_succ, port):
        h = z_succ[0]
        return all(((h >> bit) & 1) == val for bit, val in self.lits)
    def label(self): return f"forbid_header({self.lits})"


class PreserveBits(Constraint):
    """The transition must not change the given header bits (permitted
    rewrites: those that leave these bits as they were)."""
    def __init__(self, bits: Sequence[int]):
        self.bits = tuple(sorted(bits))
    def poly(self, ctx):
        # 1 + prod_i (1 + z_i + z'_i)  : some protected bit differs
        p = Poly.one()
        for i in self.bits:
            zi = Poly.var(i); zj = Poly.var(ctx.X_vars + i)
            p = p * (zi + zj).plus_one()
        return p.plus_one()
    def violated(self, z, z_succ, port):
        return any(((z[0] >> i) & 1) != ((z_succ[0] >> i) & 1) for i in self.bits)
    def label(self): return f"preserve_bits({self.bits})"


# ----------------------------------------------------------------------
# Trace predicates (restricted fragment of the DFA semantics).
# ----------------------------------------------------------------------
def pred_reach():
    return lambda w: w[-1] == "reach"


def pred_reach_avoid(forbidden_dev: int):
    return lambda w: w[-1] == "reach" and forbidden_dev not in w[:-1]


def pred_loop_free():
    return lambda w: w[-1] in ("reach", "drop")


def pred_blackhole_free():
    return lambda w: w[-1] in ("reach", "loop")


def pred_any():
    return lambda w: True


@dataclass
class Intent:
    Ctr: Tuple[Constraint, ...]
    S: Tuple[Tuple[int, int], ...]
    T: FrozenSet[Tuple[int, int]]
    trace_pred: Callable[[tuple], bool]
    label: str = "intent"
    meta: dict = field(default_factory=dict)


@dataclass
class Verdict:
    valid: bool
    kind: str = "VALID"
    rule_id: int = None
    state: Tuple[int, int] = None
    trace: tuple = None
    message: str = ""

    def __str__(self):
        if self.valid: return "VALID"
        if self.kind == "loc":
            return f"INVALID_loc(rule={self.rule_id}, z={self.state})"
        return f"INVALID_tr(trace={self.trace})"


__EXP1_EOF_1__

# ---- dsrvm.py
cat > dsrvm.py <<'__EXP1_EOF_2__'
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
__EXP1_EOF_2__

# ---- oracle.py
cat > oracle.py <<'__EXP1_EOF_3__'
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


def check_traces(ctx: Context, snap: Snapshot, intent: Intent):
    for z0 in intent.S:
        states, ports, outcome = trace(ctx, snap, z0, intent.T)
        word = tuple(s[1] for s in states) + (outcome,)
        if not intent.trace_pred(word):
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


__EXP1_EOF_3__

# ---- generator.py
cat > generator.py <<'__EXP1_EOF_4__'
"""Instance generation.

Scope: a rule matches with a disjunction of conjunctive cubes (one cube by
default; `dnf_prob` adds up to two more) and rewrites each header bit with one
of {const, var, not} (`rewrite_prob` of the rules get 1-2 non-identity bits).
The oracle and the generator share this fragment; the report states the scope.

`configure(ovs_subset=True)` restricts generation to what a single OVS flow
table can express (conjunctive masked matches, constant set-field rewrites), so
that the same generator feeds supplementary/ovs_crosscheck.py.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from common import (
    Context, Rule, Snapshot, Intent, Constraint, DROP,
    NotNextHop, NotPort, ForbidHeader, PreserveBits,
    pred_reach, pred_reach_avoid, pred_loop_free, pred_blackhole_free, pred_any,
    with_table_miss, default_link, identity_rewrite, with_fields,
)
import oracle


@dataclass
class Profile:
    dnf_prob: float = 0.25       # P(rule gets extra OR-ed cubes)
    rewrite_prob: float = 0.25   # P(rule gets a non-identity rewrite)
    ovs_subset: bool = False     # restrict to OVS-representable rules


PROFILE = Profile()


def configure(dnf_prob: Optional[float] = None,
              rewrite_prob: Optional[float] = None,
              ovs_subset: Optional[bool] = None) -> Profile:
    """Set the module-wide generation profile (call once, before generating)."""
    if dnf_prob is not None: PROFILE.dnf_prob = dnf_prob
    if rewrite_prob is not None: PROFILE.rewrite_prob = rewrite_prob
    if ovs_subset is not None: PROFILE.ovs_subset = ovs_subset
    if PROFILE.ovs_subset:
        PROFILE.dnf_prob = 0.0
    return PROFILE


def add_cli_args(ap) -> None:
    ap.add_argument("--dnf-prob", type=float, default=None,
                    help="probability that a rule has extra OR-ed match cubes "
                         "(default 0.25; 0 = conjunctive matches only)")
    ap.add_argument("--rewrite-prob", type=float, default=None,
                    help="probability that a rule has a non-identity rewrite "
                         "(default 0.25; 0 = identity rewrites only)")


def configure_from_args(args) -> Profile:
    return configure(dnf_prob=getattr(args, "dnf_prob", None),
                     rewrite_prob=getattr(args, "rewrite_prob", None))


def random_topology(rng: random.Random, b: int, n_devices: int,
                    ports_per_device: int = 2, link_prob: float = 0.75):
    devices = [f"sw{i+1}" for i in range(n_devices)]
    ports = [[f"p{j+1}" for j in range(ports_per_device)] for _ in range(n_devices)]
    ctx = Context(b, devices, ports)
    physical: Dict[Tuple[int, int], int] = {}
    for v in range(ctx.n):
        for p in ctx.ports_of[v]:
            if ctx.n > 1 and rng.random() < link_prob:
                tgt = rng.randrange(ctx.n)
                if tgt == v:
                    tgt = (v + 1) % ctx.n
                physical[(v, p)] = tgt
            else:
                physical[(v, p)] = ctx.sink
    link = default_link(ctx, physical)
    return ctx, link, physical


def random_cube(rng, ctx, min_lits=0, max_lits=3) -> Tuple[Tuple[int, int], ...]:
    k = rng.randint(min(min_lits, ctx.b), min(max_lits, ctx.b))
    bits = rng.sample(range(ctx.b), k)
    return tuple(sorted((bit, rng.randint(0, 1)) for bit in bits))


def random_match(rng, ctx):
    """Return (match_lits, match_alt)."""
    lits = random_cube(rng, ctx)
    alt = ()
    if not PROFILE.ovs_subset and rng.random() < PROFILE.dnf_prob:
        alt = tuple(random_cube(rng, ctx, min_lits=1)
                    for _ in range(rng.randint(1, 2)))
    return lits, alt


def random_bit_expr(rng, ctx):
    if PROFILE.ovs_subset:
        return ("const", rng.randint(0, 1))
    kind = rng.choice(["const", "var", "not"])
    if kind == "const": return ("const", rng.randint(0, 1))
    return (kind, rng.randrange(ctx.b))


def random_rewrite(rng, ctx, avoid=()) -> Tuple[Tuple, ...]:
    """Random rewrite; output positions in `avoid` are always left as identity."""
    rw = list(identity_rewrite(ctx.b))
    free = [i for i in range(ctx.b) if i not in avoid]
    if free and rng.random() < PROFILE.rewrite_prob:
        for i in rng.sample(free, rng.randint(1, min(2, len(free)))):
            rw[i] = random_bit_expr(rng, ctx)
    return tuple(rw)


def random_rule(rng, ctx, rid, device, port=None, priority=None,
                avoid=()) -> Rule:
    lits, alt = random_match(rng, ctx)
    if port is None:
        port = rng.choice(ctx.ports_of[device]) if ctx.ports_of[device] else DROP
    if priority is None:
        priority = rng.randint(1, 10)
    return Rule(rid=rid, device=device, match_lits=lits, match_alt=alt,
                rewrite=random_rewrite(rng, ctx, avoid), port=port, priority=priority)


def random_rules(rng, ctx, per_device=3, start_rid=0, avoid=()) -> Tuple[Rule, ...]:
    rules: List[Rule] = []
    rid = start_rid
    for v in range(ctx.n):
        for _ in range(rng.randint(1, per_device)):
            rules.append(random_rule(rng, ctx, rid, v, avoid=avoid))
            rid += 1
    return with_table_miss(ctx, rules)


def snapshot(ctx: Context, rules: Sequence[Rule], link, physical=None) -> Snapshot:
    return Snapshot(rules=tuple(rules), link=dict(link),
                    physical=dict(physical) if physical is not None else None)


def source_set(ctx: Context, rng: random.Random, ingress: int = 1):
    """S = all headers at `ingress` randomly chosen ingress devices."""
    devs = rng.sample(range(ctx.n), min(ingress, ctx.n))
    return tuple((h, v) for v in devs for h in ctx.headers())


def _prefer_linked(ctx, snap, path_devs, candidates):
    """Candidates that some device in path_devs has a live link to (so that a
    fault steering traffic there is physically possible); else all candidates."""
    linked = [u for u in candidates
              if any(snap.link.get((v, p), ctx.sink) == u
                     for v in path_devs if v in ctx.ports_of for p in ctx.ports_of[v])]
    return linked or list(candidates)


INTENT_KINDS = ("reach", "reach_avoid", "loop_free", "blackhole_free",
                "not_next_hop", "not_port", "forbid_header")


def build_intent_from_clean(ctx: Context, snap: Snapshot, rng: random.Random,
                            kind: str = "reach", ingress: int = 1,
                            S=None) -> Optional[Intent]:
    """Build an intent that `snap` satisfies (checked with the oracle).

    `S` (optional) fixes the raw source set; otherwise it is drawn with
    `ingress` ingress devices.  Source states whose clean trace is trivial
    (fewer than three states) are dropped, so the returned intent.S may be a
    subset of the raw source set; callers that mutate the network must use
    intent.S, not the raw set.
    """
    raw_S = list(S) if S is not None else list(source_set(ctx, rng, ingress=ingress))
    terminals = {z0: oracle.terminal_trace(ctx, snap, z0) for z0 in raw_S}
    S = [z0 for z0 in raw_S if len(terminals[z0][0]) >= 3]
    if not S:
        return None
    terminals = {z0: terminals[z0] for z0 in S}
    meta_base = {"raw_S_size": len(raw_S)}

    if kind in ("reach", "reach_avoid", "blackhole_free"):
        for z0 in S:
            if terminals[z0][2] == "loop":
                return None
        T = set()
        for z0 in S:
            states, _, outcome = terminals[z0]
            if outcome == "drop":
                T.add(states[-2])
            else:
                return None
        T = frozenset(T)

        if kind == "reach":
            intent = Intent(Ctr=(), S=tuple(S), T=T,
                            trace_pred=pred_reach(), label="reach")
        elif kind == "reach_avoid":
            visited = set()
            for z0 in S:
                for st in terminals[z0][0]:
                    visited.add(st[1])
            candidates = [v for v in range(ctx.n) if v not in visited]
            if not candidates: return None
            candidates = _prefer_linked(ctx, snap, visited, candidates)
            u = rng.choice(candidates)
            intent = Intent(Ctr=(), S=tuple(S), T=T,
                            trace_pred=pred_reach_avoid(u),
                            label=f"reach_avoid({u})",
                            meta={"forbidden_dev": u})
        else:
            intent = Intent(Ctr=(), S=tuple(S), T=T,
                            trace_pred=pred_blackhole_free(),
                            label="blackhole_free")

    elif kind == "loop_free":
        for z0 in S:
            if terminals[z0][2] == "loop":
                return None
        intent = Intent(Ctr=(), S=tuple(S), T=frozenset(),
                        trace_pred=pred_loop_free(), label="loop_free")

    elif kind == "not_next_hop":
        next_hops = set()
        for z0 in S:
            for st in terminals[z0][0][1:]:
                next_hops.add(st[1])
        candidates = [v for v in range(ctx.n) if v not in next_hops]
        if not candidates: return None
        on_path = {st[1] for z0 in S for st in terminals[z0][0]} - {ctx.sink}
        candidates = _prefer_linked(ctx, snap, on_path, candidates)
        u = rng.choice(candidates)
        intent = Intent(Ctr=(NotNextHop(u),), S=tuple(S), T=frozenset(),
                        trace_pred=pred_any(), label=f"not_next_hop({u})",
                        meta={"forbidden_dev": u})

    elif kind == "not_port":
        used = set()
        for z0 in S:
            used.update(terminals[z0][1])
        candidates = [p for p in range(1, ctx.tilde_O) if p not in used]
        if not candidates: return None
        p = rng.choice(candidates)
        intent = Intent(Ctr=(NotPort(p),), S=tuple(S), T=frozenset(),
                        trace_pred=pred_any(), label=f"not_port({p})",
                        meta={"forbidden_port": p})

    elif kind == "forbid_header":
        succ_headers = set()
        for z0 in S:
            for st in terminals[z0][0][1:]:
                succ_headers.add(st[0])
        if not succ_headers: return None
        chosen = None
        for _ in range(64):
            lits = random_cube(rng, ctx, min_lits=1)
            hit = any(all(((h >> bit) & 1) == val for bit, val in lits)
                      for h in succ_headers)
            if not hit:
                chosen = lits; break
        if chosen is None: return None
        intent = Intent(Ctr=(ForbidHeader(chosen),), S=tuple(S), T=frozenset(),
                        trace_pred=pred_any(),
                        label=f"forbid_header({chosen})",
                        meta={"forbidden_lits": chosen})

    else:
        raise ValueError(kind)

    intent.meta.update(meta_base)
    if not oracle.verify(ctx, snap, intent).valid:
        return None
    return intent


def random_intent(rng, ctx, snap, S=None, ingress: int = 1,
                  kinds: Sequence[str] = INTENT_KINDS) -> Optional[Intent]:
    """An intent of a random kind that `snap` satisfies (None if none builds)."""
    order = list(kinds)
    rng.shuffle(order)
    for kind in order:
        intent = build_intent_from_clean(ctx, snap, rng, kind=kind,
                                         ingress=ingress, S=S)
        if intent is not None:
            return intent
    return None


def build_forbid_header_intent_from_difference(ctx, clean, mut, S, rng,
                                               max_tries=64):
    clean_h = set()
    for z0 in S:
        states, _, _ = oracle.terminal_trace(ctx, clean, z0)
        for st in states[1:]: clean_h.add(st[0])
    mut_h = set()
    for z0 in S:
        states, _, _ = oracle.terminal_trace(ctx, mut, z0)
        for st in states[1:]: mut_h.add(st[0])
    novel = mut_h - clean_h
    if not novel: return None
    novel = sorted(novel)
    for _ in range(max_tries):
        h_target = rng.choice(novel)
        k = rng.randint(1, min(3, ctx.b))
        bits = rng.sample(range(ctx.b), k)
        lits = tuple(sorted((bit, (h_target >> bit) & 1) for bit in bits))
        if any(all(((h >> bit) & 1) == val for bit, val in lits)
               for h in clean_h):
            continue
        intent = Intent(Ctr=(ForbidHeader(lits),), S=tuple(S), T=frozenset(),
                        trace_pred=pred_any(),
                        label=f"forbid_header({lits})",
                        meta={"forbidden_lits": lits, "raw_S_size": len(S)})
        if oracle.verify(ctx, clean, intent).valid:
            return intent
    return None


# ----------------------------------------------------------------- mutations
def _selected_states(ctx, snap, S):
    out = []
    for z in S:
        r = oracle.select_rule(snap, z[0], z[1])
        if r is not None and not r.is_table_miss:
            out.append((z, r))
    return out


def _replace_rule(snap: Snapshot, new: Rule) -> Snapshot:
    rules = tuple(new if x.rid == new.rid else x for x in snap.rules)
    return Snapshot(rules=rules, link=dict(snap.link), physical=dict(snap.physical))


def _add_rule(ctx, snap: Snapshot, new: Rule) -> Snapshot:
    rules = with_table_miss(ctx, snap.rules + (new,))
    return Snapshot(rules=rules, link=dict(snap.link), physical=dict(snap.physical))


def _fresh_rid(snap: Snapshot) -> int:
    return max(x.rid for x in snap.rules) + 1


def mutate_blackhole(rng, ctx, snap, S):
    cands = _selected_states(ctx, snap, S)
    if not cands: return None
    z, r = rng.choice(cands)
    return _replace_rule(snap, with_fields(r, port=DROP))


def mutate_loop(rng, ctx, snap, S):
    cands = _selected_states(ctx, snap, S)
    if not cands: return None
    z, r = rng.choice(cands)
    states, _, _ = oracle.terminal_trace(ctx, snap, z)
    if len(states) < 3: return None
    back_dev = states[-2][1]
    ports = [p for p in ctx.ports_of[r.device]
             if snap.link.get((r.device, p), ctx.sink) == back_dev]
    if not ports: return None
    new = with_fields(r, rid=_fresh_rid(snap), rewrite=identity_rewrite(ctx.b),
                      port=ports[0], priority=r.priority + 1)
    return _add_rule(ctx, snap, new)


def mutate_wrong_next_hop(rng, ctx, snap, S, forbidden: int):
    cands = _selected_states(ctx, snap, S)
    rng.shuffle(cands)
    for z, r in cands:
        ports = [p for p in ctx.ports_of[r.device]
                 if snap.link.get((r.device, p), ctx.sink) == forbidden]
        if ports:
            return _replace_rule(snap, with_fields(r, port=rng.choice(ports)))
    return None


def mutate_loop(rng, ctx, snap, S):
    """Close a cycle on a clean trace: at an on-path device d_j add a top-priority
    exact-match rule for the header h_j seen there, rewriting the header back to
    h_m and sending it to the earlier on-path device d_m (m < j) over a live
    link.  The state (h_m, d_m) then repeats."""
    zs = list(S); rng.shuffle(zs)
    for z0 in zs[:16]:
        states, _, _ = oracle.terminal_trace(ctx, snap, z0)
        real = [st for st in states if st[1] != ctx.sink]
        opts = []
        for j in range(1, len(real)):
            dj = real[j][1]
            for m in range(j):
                for p in ctx.ports_of[dj]:
                    if snap.link.get((dj, p), ctx.sink) == real[m][1]:
                        opts.append((j, m, p))
        if not opts: continue
        j, m, p = rng.choice(opts)
        hj, dj = real[j]
        hm, _ = real[m]
        exact = tuple((bit, (hj >> bit) & 1) for bit in range(ctx.b))
        back = tuple(("const", (hm >> bit) & 1) for bit in range(ctx.b))
        new = Rule(rid=_fresh_rid(snap), device=dj, match_lits=exact,
                   rewrite=back, port=p, priority=10 ** 6)
        return _add_rule(ctx, snap, new)
    return None


def mutate_waypoint(rng, ctx, snap, S, forbidden_dev: int):
    """Reroute through the forbidden device: at an on-path device with a live
    link to it, add a top-priority rule (same match as the selected rule)."""
    cands = _selected_states(ctx, snap, S)
    rng.shuffle(cands)
    for z, r in cands:
        states, _, _ = oracle.terminal_trace(ctx, snap, z)
        for st in states:
            v = st[1]
            if v == ctx.sink: continue
            ports = [p for p in ctx.ports_of[v]
                     if snap.link.get((v, p), ctx.sink) == forbidden_dev]
            if not ports: continue
            rv = oracle.select_rule(snap, st[0], v)
            if rv is None or rv.is_table_miss: continue
            new = with_fields(rv, rid=_fresh_rid(snap),
                              rewrite=identity_rewrite(ctx.b), port=ports[0],
                              priority=10 ** 6)
            return _add_rule(ctx, snap, new)
    return None


def mutate_priority_shadow(rng, ctx, snap, S):
    cands = _selected_states(ctx, snap, S)
    if not cands: return None
    z, r = rng.choice(cands)
    new = with_fields(r, rid=_fresh_rid(snap), rewrite=identity_rewrite(ctx.b),
                      port=DROP, priority=r.priority + 5)
    return _add_rule(ctx, snap, new)


def untouched_bits(ctx, snap) -> Tuple[int, ...]:
    """Header bits that no rule of the snapshot rewrites (identity everywhere)."""
    return tuple(i for i in range(ctx.b)
                 if all(r.rewrite[i] == ("var", i) for r in snap.rules))


def mutate_rewrite(rng, ctx, snap, S, protected):
    """Make a selected rule rewrite one protected bit (const or flipped/copied)."""
    cands = _selected_states(ctx, snap, S)
    if not cands or not protected: return None
    z, r = rng.choice(cands)
    i = rng.choice(list(protected))
    options = [("const", 0), ("const", 1)]
    if not PROFILE.ovs_subset:
        options += [("not", i)] + [("var", j) for j in range(ctx.b) if j != i]
    new_rewrite = list(r.rewrite)
    new_rewrite[i] = rng.choice(options)
    return _replace_rule(snap, with_fields(r, rewrite=tuple(new_rewrite)))


def mutate_link_failure(rng, ctx, snap, S):
    used = []
    for z0 in S:
        states, ports, _ = oracle.terminal_trace(ctx, snap, z0)
        for i, p in enumerate(ports):
            if snap.link.get((states[i][1], p), ctx.sink) != ctx.sink:
                used.append((states[i][1], p))
    if not used: return None
    v, p = rng.choice(used)
    link = dict(snap.link); link[(v, p)] = ctx.sink
    return Snapshot(rules=snap.rules, link=link, physical=dict(snap.physical))


FAULT_CLASSES = (
    "blackhole", "loop", "wrong_next_hop", "waypoint",
    "priority_shadowing", "rewrite", "link_failure", "clean_control",
)


def make_fault_instance(rng, ctx, snap, S, fault_class: str):
    """Build (mutated snapshot, intent, fault_class) or None.

    `S` is the raw ingress source set.  The intent is built on that same set;
    every mutation is then drawn from, and verified against, intent.S, so the
    mutation is effective for at least one source state of the intent that
    detects it.  Acceptance requires the oracle to confirm clean=VALID and
    mutated=INVALID (clean control: both VALID).
    """
    if fault_class == "clean_control":
        intent = build_intent_from_clean(ctx, snap, rng, kind="reach", S=S)
        if intent is None: return None
        if not oracle.verify(ctx, snap, intent).valid: return None
        return snap, intent, fault_class

    if fault_class == "rewrite":
        protected = untouched_bits(ctx, snap)
        if not protected: return None
        P = tuple(sorted(rng.sample(list(protected),
                                    rng.randint(1, min(2, len(protected))))))
        intent = build_intent_from_clean(ctx, snap, rng, kind="reach", S=S)
        if intent is None: return None
        intent = Intent(Ctr=(PreserveBits(P),), S=intent.S, T=frozenset(),
                        trace_pred=pred_any(), label=f"preserve_bits({P})",
                        meta={"protected_bits": P,
                              "raw_S_size": intent.meta.get("raw_S_size")})
        mut = mutate_rewrite(rng, ctx, snap, intent.S, P)
    else:
        kind = {"blackhole": "blackhole_free", "loop": "loop_free",
                "wrong_next_hop": "not_next_hop", "waypoint": "reach_avoid",
                "priority_shadowing": "reach", "link_failure": "reach"}[fault_class]
        intent = build_intent_from_clean(ctx, snap, rng, kind=kind, S=S)
        if intent is None: return None
        S_eff = intent.S
        if fault_class == "blackhole":
            mut = mutate_blackhole(rng, ctx, snap, S_eff)
        elif fault_class == "loop":
            mut = mutate_loop(rng, ctx, snap, S_eff)
        elif fault_class == "wrong_next_hop":
            mut = mutate_wrong_next_hop(rng, ctx, snap, S_eff,
                                        intent.meta["forbidden_dev"])
        elif fault_class == "waypoint":
            mut = mutate_waypoint(rng, ctx, snap, S_eff,
                                  intent.meta["forbidden_dev"])
        elif fault_class == "priority_shadowing":
            mut = mutate_priority_shadow(rng, ctx, snap, S_eff)
        else:
            mut = mutate_link_failure(rng, ctx, snap, S_eff)

    if mut is None: return None
    if not oracle.verify(ctx, snap, intent).valid: return None
    if oracle.verify(ctx, mut, intent).valid: return None
    if intent.Ctr and not local_violation_reachable(ctx, mut, intent):
        return None
    return mut, intent, fault_class


def local_violation_reachable(ctx, snap, intent) -> bool:
    """Some transition taken on a trace from a source state in intent.S violates
    a transition-local constraint (the mutation is effective for S, not merely
    somewhere in the unreachable part of X)."""
    for z0 in intent.S:
        states, ports, _ = oracle.terminal_trace(ctx, snap, z0)
        for k, port in enumerate(ports):
            if any(g.violated(states[k], states[k + 1], port) for g in intent.Ctr):
                return True
    return False


# ------------------------------------------------------- runtime events
def _modified_rule(rng, ctx, r: Rule) -> Optional[Rule]:
    """A state-changing modification of rule r (port, priority, rewrite or match)."""
    kinds = ["port", "priority", "rewrite", "match"]
    rng.shuffle(kinds)
    for kind in kinds:
        if kind == "port":
            alt = [p for p in ctx.ports_of[r.device] if p != r.port]
            if alt:
                return with_fields(r, port=rng.choice(alt))
        elif kind == "priority":
            alt = [x for x in range(1, 11) if x != r.priority]
            return with_fields(r, priority=rng.choice(alt))
        elif kind == "rewrite":
            new = random_rewrite(rng, ctx)
            if new != r.rewrite:
                return with_fields(r, rewrite=new)
            i = rng.randrange(ctx.b)
            lst = list(r.rewrite)
            lst[i] = random_bit_expr(rng, ctx)
            if tuple(lst) != r.rewrite:
                return with_fields(r, rewrite=tuple(lst))
        else:
            lits, alt = random_match(rng, ctx)
            if (lits, alt) != (r.match_lits, r.match_alt):
                return with_fields(r, match_lits=lits, match_alt=alt)
    return None


def random_effective_event(rng, ctx, snap, next_rid):
    """Return (event, new_snapshot) with new_snapshot != snap, or None.

    Only events that actually change the state are emitted:
      * add / remove / modify (port, priority, rewrite or match really changes)
      * link_down on a currently-up link
      * link_up on a currently-down link that has a physical neighbour
    """
    kinds = ["add", "remove", "modify"]

    up_links = [(v, p) for v in range(ctx.n) for p in ctx.ports_of[v]
                if snap.link.get((v, p), ctx.sink) != ctx.sink]
    down_links = [(v, p) for v in range(ctx.n) for p in ctx.ports_of[v]
                  if snap.link.get((v, p), ctx.sink) == ctx.sink
                  and snap.physical.get((v, p), ctx.sink) != ctx.sink]
    if up_links: kinds.append("link_down")
    if down_links: kinds.append("link_up")

    kind = rng.choice(kinds)

    if kind == "add":
        v = rng.randrange(ctx.n)
        r = random_rule(rng, ctx, next_rid, v)
        rules = with_table_miss(ctx, snap.rules + (r,))
        return ("add", r), Snapshot(rules=rules, link=dict(snap.link),
                                    physical=dict(snap.physical))

    if kind == "remove":
        removable = [r for r in snap.rules if not r.is_table_miss]
        if not removable: return None
        r = rng.choice(removable)
        rules = with_table_miss(
            ctx, tuple(x for x in snap.rules if x.rid != r.rid))
        return ("remove", r), Snapshot(rules=rules, link=dict(snap.link),
                                       physical=dict(snap.physical))

    if kind == "modify":
        modifiable = [r for r in snap.rules if not r.is_table_miss]
        if not modifiable: return None
        r = rng.choice(modifiable)
        new_r = _modified_rule(rng, ctx, r)
        if new_r is None: return None
        rules = with_table_miss(
            ctx, tuple(new_r if x.rid == r.rid else x for x in snap.rules))
        return ("modify", r, new_r), Snapshot(rules=rules, link=dict(snap.link),
                                              physical=dict(snap.physical))

    if kind == "link_down":
        v, p = rng.choice(up_links)
        link = dict(snap.link); link[(v, p)] = ctx.sink
        return ("link_down", v, p), Snapshot(rules=snap.rules, link=link,
                                             physical=dict(snap.physical))

    if kind == "link_up":
        v, p = rng.choice(down_links)
        link = dict(snap.link)
        link[(v, p)] = snap.physical.get((v, p), ctx.sink)
        return ("link_up", v, p), Snapshot(rules=snap.rules, link=link,
                                           physical=dict(snap.physical))

    return None
__EXP1_EOF_4__

# ---- checks.py
cat > checks.py <<'__EXP1_EOF_5__'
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
__EXP1_EOF_5__

# ---- invariants.py
cat > invariants.py <<'__EXP1_EOF_6__'
"""Model invariants checked at runtime (Section 4.1, "Checks").

* Lemma (disjointness)        -> check_disjointness (per device)
* sum of M^eff over a device  -> check_sum_is_chi
* Proposition (encoding)      -> check_encoding (pointwise; exhaustive on the
                                 valid state space for small b)
* Proposition (update)        -> safe_set_for + check_update_locality

Phi_t is never expanded into a polynomial here (see dsrvm.PhiEvaluator).
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from common import Context, Poly, Snapshot, Rule
import dsrvm


def check_disjointness(ctx: Context, snap: Snapshot, eff=None) -> List[str]:
    """M_a^eff * M_b^eff = 0 for every pair of rules of the same device."""
    if eff is None:
        eff = dsrvm.effective_matches(ctx, snap)
    failures = []
    for v in ctx.dsink:
        rids = [r.rid for r in snap.rules_of(v)]
        for i in range(len(rids)):
            for j in range(i + 1, len(rids)):
                a, b = rids[i], rids[j]
                if not (eff[a] * eff[b]).is_zero():
                    failures.append(f"M_{a}^eff * M_{b}^eff != 0 (device {v})")
    return failures


def check_sum_is_chi(ctx: Context, snap: Snapshot, eff=None) -> List[str]:
    """sum_{r on v} M_r^eff = chi_v for every device v (table-miss totality)."""
    if eff is None:
        eff = dsrvm.effective_matches(ctx, snap)
    failures = []
    for v in ctx.dsink:
        total = Poly.zero()
        for r in snap.rules_of(v):
            total = total + eff[r.rid]
        chi = ctx.chi_device_poly(v, offset=0)
        if not (total + chi).is_zero():
            failures.append(f"sum of M^eff over device {v} != chi_{v}")
    return failures


def check_encoding(ctx: Context, snap: Snapshot, eff=None,
                   exhaustive: bool = False, f=None) -> List[str]:
    """Phi_t(z, f_t(z)) = 1 for all z, and exactly one rule contributes the
    selected transition.  With exhaustive=True also checks Phi_t = chi_{R_t}
    on every (z, z', o) of the valid space (device codes <= n, ports <= |O|)."""
    if eff is None:
        eff = dsrvm.effective_matches(ctx, snap)
    if f is None:
        f = dsrvm.forwarding(ctx, snap, eff=eff)
    ev = dsrvm.PhiEvaluator(ctx, snap, eff=eff)
    failures: List[str] = []

    active: Dict[Tuple[int, int], List[Rule]] = {}
    for z in ctx.all_states():
        z_vals = ctx.state_vals(z[0], z[1], offset=0)
        active[z] = ev.active_rules(z_vals)

    for z in ctx.all_states():
        z_succ, port = f[z]
        z_vals = ctx.state_vals(z[0], z[1], offset=0)
        phi = 0
        for r in active[z]:
            phi ^= ev.indicator(r, z_vals, z_succ, port)
        if phi != 1:
            failures.append(f"Phi_t(z={z}, f_t(z)) != 1")

        contributors = sum(1 for r in active[z]
                           if dsrvm.action_of(ctx, snap, r, z) == (z_succ, port))
        if contributors != 1:
            failures.append(
                f"{contributors} rules contribute to the selected transition at z={z}")

    if exhaustive:
        states = list(ctx.all_states())
        for z in states:
            z_vals = ctx.state_vals(z[0], z[1], offset=0)
            rs = active[z]
            for z_succ in states:
                for port in range(ctx.tilde_O):
                    phi = 0
                    for r in rs:
                        phi ^= ev.indicator(r, z_vals, z_succ, port)
                    expected = 1 if (f[z] == (z_succ, port)) else 0
                    if phi != expected:
                        failures.append(
                            f"Phi_t mismatch at w=(z={z}, z'={z_succ}, o={port})")
    return failures


def check_update_locality(ctx: Context, prev: Snapshot, nxt: Snapshot,
                          event, safe_set, f_prev=None, f_next=None) -> List[str]:
    """f_{t+1} = f_t outside the safe set U(e_t)."""
    if f_prev is None: f_prev = dsrvm.forwarding(ctx, prev)
    if f_next is None: f_next = dsrvm.forwarding(ctx, nxt)
    failures = []
    for z in ctx.all_states():
        if z in safe_set: continue
        if f_prev[z] != f_next[z]:
            failures.append(
                f"f changed outside U(e_t) at z={z}: {f_prev[z]} -> {f_next[z]}")
    return failures


def safe_set_for(ctx: Context, prev: Snapshot, nxt: Snapshot, event,
                 f_prev=None, eff_prev=None, eff_next=None) -> set:
    """U(e_t): the states whose selected transition the event may change.

    add/remove/modify: the effective match of the touched rule before and/or
    after the event (a state where the rule is selected neither before nor
    after keeps its winner).  link up/down: states of the device whose selected
    rule uses the toggled port.
    """
    kind = event[0]
    U = set()

    if kind in ("add", "remove", "modify"):
        if eff_prev is None: eff_prev = dsrvm.effective_matches(ctx, prev)
        if eff_next is None: eff_next = dsrvm.effective_matches(ctx, nxt)

    if kind == "add":
        r = event[1]
        for z in ctx.all_states():
            if z[1] != r.device: continue
            if eff_next[r.rid].eval(ctx.state_vals(z[0], z[1], offset=0)):
                U.add(z)
    elif kind == "remove":
        r = event[1]
        for z in ctx.all_states():
            if z[1] != r.device: continue
            if eff_prev[r.rid].eval(ctx.state_vals(z[0], z[1], offset=0)):
                U.add(z)
    elif kind == "modify":
        _, old, new = event
        for z in ctx.all_states():
            if z[1] != old.device: continue
            vals = ctx.state_vals(z[0], z[1], offset=0)
            if eff_prev[old.rid].eval(vals) or eff_next[new.rid].eval(vals):
                U.add(z)
    elif kind in ("link_down", "link_up"):
        v, p = event[1], event[2]
        if f_prev is None: f_prev = dsrvm.forwarding(ctx, prev)
        for z in ctx.all_states():
            if z[1] == v and f_prev[z][1] == p:
                U.add(z)
    return U
__EXP1_EOF_6__

# ---- partA.py
cat > partA.py <<'__EXP1_EOF_7__'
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

        # ---- primary check: pointwise forwarding equality
        _, bad_c, wit_c = checks.forwarding_mismatches(ctx, clean)
        _, bad_m, wit_m = checks.forwarding_mismatches(ctx, mut)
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
            coverage["rules_dnf"] += int(not r.is_conjunctive())
            coverage["rules_rewrite"] += int(
                r.rewrite != generator.identity_rewrite(ctx.b))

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
                 or out["invariant_failures"] or out["n_witness_failures"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
__EXP1_EOF_7__

# ---- partB.py
cat > partB.py <<'__EXP1_EOF_8__'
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
    verdict_hist = Counter()
    intent_hist = Counter()
    event_hist = Counter()

    def evaluate(ctx, snap, intent, s, step, event_label):
        """Compare DSRVM and oracle on one state; returns f_dsrvm."""
        nonlocal n_states
        f_d, bad, wit = checks.forwarding_mismatches(ctx, snap)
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
            label = str(event)

            # update locality needs the previous and the next forwarding table
            eff_prev = dsrvm.effective_matches(ctx, snap)
            eff_next = dsrvm.effective_matches(ctx, nxt)
            U = invariants.safe_set_for(ctx, snap, nxt, event, f_prev=f_prev,
                                        eff_prev=eff_prev, eff_next=eff_next)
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
                    "rewrite_prob": generator.PROFILE.rewrite_prob},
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
    bad = (out["disagreements"] or out["f_mismatches"] or out["locality_failures"]
           or out["invariant_failures"] or out["witness_failures"])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
__EXP1_EOF_8__

# ---- table_miss.py
cat > table_miss.py <<'__EXP1_EOF_9__'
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


__EXP1_EOF_9__

# ---- selftest.py
cat > selftest.py <<'__EXP1_EOF_10__'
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
__EXP1_EOF_10__

# ---- report.py
cat > report.py <<'__EXP1_EOF_11__'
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
__EXP1_EOF_11__

# ---- run_exp1.sh
cat > run_exp1.sh <<'__EXP1_EOF_12__'
#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Experiment 1 orchestrator --- Semantic Consistency (RQ1)
#
#   ./run_exp1.sh --quick                 smoke run (about 1 minute)
#   ./run_exp1.sh                         full run (5 seeds)
#   ./run_exp1.sh --jobs 4                run seeds in parallel
#   ./run_exp1.sh --ovs                   also run the OVS cross-check (needs OVS)
#   ./run_exp1.sh --no-selftest           skip the injected-bug self-test
#   ./run_exp1.sh --dnf-prob 0 --rewrite-prob 0     conjunctive/identity only
#
# Exit status: 0 iff every check passed (see results/report.md).
# ---------------------------------------------------------------------------
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

SEEDS=(1 2 3 4 5)
OUT_DIR="results"
PART_A_PER_CLASS=25
PART_B_SCENARIOS=50
PART_B_EVENTS=20
INGRESS=1
QUICK=0
JOBS=1
OVS=0
SELFTEST=1
OVS_PER_CLASS=6
GEN_ARGS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --quick) QUICK=1; shift ;;
    --seeds) shift; SEEDS=()
      while [[ $# -gt 0 && ! "$1" =~ ^-- ]]; do SEEDS+=("$1"); shift; done ;;
    --out) OUT_DIR="$2"; shift 2 ;;
    --per-class) PART_A_PER_CLASS="$2"; shift 2 ;;
    --scenarios) PART_B_SCENARIOS="$2"; shift 2 ;;
    --events) PART_B_EVENTS="$2"; shift 2 ;;
    --ingress) INGRESS="$2"; shift 2 ;;
    --jobs) JOBS="$2"; shift 2 ;;
    --ovs) OVS=1; shift ;;
    --no-selftest) SELFTEST=0; shift ;;
    --dnf-prob) GEN_ARGS+=(--dnf-prob "$2"); shift 2 ;;
    --rewrite-prob) GEN_ARGS+=(--rewrite-prob "$2"); shift 2 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

if [[ "$QUICK" -eq 1 ]]; then
  SEEDS=(1)
  PART_A_PER_CLASS=2
  PART_B_SCENARIOS=3
  PART_B_EVENTS=5
  OVS_PER_CLASS=2
  SELFTEST=0
fi

PY="${PYTHON:-python3}"
mkdir -p "$OUT_DIR"
FAIL=0

echo "=============================================================="
echo " Experiment 1 --- Semantic Consistency (RQ1)"
echo " seeds            : ${SEEDS[*]}   (jobs: $JOBS)"
echo " out dir          : $OUT_DIR"
echo " Part A per class : $PART_A_PER_CLASS (exact accepted)"
echo " Part B scenarios : $PART_B_SCENARIOS x $PART_B_EVENTS effective events"
echo " generator flags  : ${GEN_ARGS[*]:-(defaults)}"
echo "=============================================================="

run_seeds() {   # run_seeds <script> <out-prefix> <extra args...>
  local script="$1" prefix="$2"; shift 2
  printf '%s\n' "${SEEDS[@]}" | xargs -P "$JOBS" -I{} \
    "$PY" "$script" --seed {} "$@" --out "$OUT_DIR/${prefix}_seed{}.json" "${GEN_ARGS[@]}" \
    || FAIL=1
}

echo; echo "[1] Part A --- fault-directed semantic tests"
run_seeds partA.py partA --per-class "$PART_A_PER_CLASS" --ingress "$INGRESS"

echo; echo "[2] Part B --- runtime transition tests"
run_seeds partB.py partB --scenarios "$PART_B_SCENARIOS" --events "$PART_B_EVENTS" --ingress "$INGRESS"

echo; echo "[3] Direct table-miss test"
"$PY" table_miss.py --out "$OUT_DIR/tablemiss.json" || FAIL=1

if [[ "$SELFTEST" -eq 1 ]]; then
  echo; echo "[4] Harness self-test (injected DSRVM bugs)"
  "$PY" selftest.py --out "$OUT_DIR/selftest.json" || FAIL=1
fi

if [[ "$OVS" -eq 1 ]]; then
  echo; echo "[5] OVS cross-check (supplementary)"
  bash supplementary/start_ovs_userspace.sh || true
  "$PY" supplementary/ovs_crosscheck.py --seed "${SEEDS[0]}" \
      --per-class "$OVS_PER_CLASS" --out "$OUT_DIR/ovs.json" || FAIL=1
fi

echo; echo "[report] aggregating $OUT_DIR"
"$PY" report.py --in-dir "$OUT_DIR" --out "$OUT_DIR/report.md" || FAIL=1

echo
if [[ "$FAIL" -eq 0 ]]; then
  echo "ALL CHECKS PASSED.  Summary: $OUT_DIR/report.md   LaTeX table: $OUT_DIR/table_partA.tex"
else
  echo "SOME CHECKS FAILED.  See $OUT_DIR/report.md and the per-seed JSON files."
fi
exit "$FAIL"
__EXP1_EOF_12__

# ---- supplementary/ovs_crosscheck.py
cat > supplementary/ovs_crosscheck.py <<'__EXP1_EOF_13__'
"""Supplementary: cross-check the oracle against Open vSwitch.

Each scenario is compiled into one OVS bridge per device; every live directed
link (v, port) -> u becomes a patch-port pair, so a packet traced with
`ovs-appctl ofproto/trace` is forwarded hop by hop across bridges exactly as
the model's states (header, device) evolve.  Header bit i is bit i of eth_src,
which OVS can match with an arbitrary mask and rewrite with a masked set-field.

Representable subset (the generator is run with ovs_subset=True):
    conjunctive masked matches, constant set-field rewrites, one table per
    device, single output port or drop.
Priorities are re-ranked per device (1..k) so that OVS never sees equal
priorities; table-miss is priority 0 / drop.

Compared per sampled source state (h, ingress device), hop by hop:
    * the device (bridge) visited,
    * the rule selected there (OVS reports the matched flow's priority, which
      the compiler assigns as the rule's rank on its device); a wrong header
      rewrite upstream changes which rule matches downstream, so this also
      validates the rewrites,
    * loop vs. termination (OVS cuts loops with its translation-depth limit).
(OVS's "Final flow" is not used: it only reports changes made inside the LAST
bridge, not rewrites performed in earlier bridges.)

This is NOT a Mininet experiment: the topology is emulated by OVS bridges
inside one switch daemon (userspace datapath).  Start it with
supplementary/start_ovs_userspace.sh, or run with --dry-run to only print the
compiled configuration.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import generator
import oracle
from common import DROP, Context, Snapshot

OFV = "OpenFlow13"
DEPTH_MARK = "over max translation depth"


# ---------------------------------------------------------------- compile
def mac(value: int) -> str:
    return ":".join(f"{(value >> (8 * i)) & 0xff:02x}" for i in range(5, -1, -1))


def representable(snap: Snapshot, b: int) -> bool:
    for r in snap.rules:
        if not r.is_conjunctive(): return False
        for i, e in enumerate(r.rewrite):
            if e != ("var", i) and e[0] != "const": return False
    return True


def bridge(v: int) -> str: return f"xs{v}"
def out_port(v: int, p: int) -> str: return f"o{v}_{p}"
def in_port(v: int, p: int) -> str: return f"i{v}_{p}"


def compile_topology(ctx: Context, snap: Snapshot):
    """Returns (ovs-vsctl argv tail, {(v,p): True for live patch links})."""
    argv, live = [], {}
    for v in range(ctx.n):
        argv += ["--", "--may-exist", "add-br", bridge(v), "--",
                 "set", "bridge", bridge(v), "datapath_type=netdev",
                 f"protocols={OFV}", "fail-mode=secure"]
    for v in range(ctx.n):
        for p in ctx.ports_of[v]:
            u = snap.link.get((v, p), ctx.sink)
            if u == ctx.sink: continue
            live[(v, p)] = True
            argv += ["--", "add-port", bridge(v), out_port(v, p), "--",
                     "set", "interface", out_port(v, p), "type=patch",
                     f"options:peer={in_port(v, p)}",
                     "--", "add-port", bridge(u), in_port(v, p), "--",
                     "set", "interface", in_port(v, p), "type=patch",
                     f"options:peer={out_port(v, p)}"]
    return argv, live


def rank_map(ctx: Context, snap: Snapshot):
    """{(device, rid): OVS priority}: precedence rank 1..k per device, table-miss 0."""
    ranks = {}
    for v in range(ctx.n):
        rules = [r for r in snap.rules if r.device == v]
        rules.sort(key=lambda r: (r.priority, -r.rid))   # ascending precedence
        k = 0
        for r in rules:
            if r.is_table_miss:
                ranks[(v, r.rid)] = 0
            else:
                k += 1; ranks[(v, r.rid)] = k
    return ranks


def compile_flows(ctx: Context, snap: Snapshot, live):
    """{device: [flow strings]} for ovs-ofctl add-flows."""
    flows = {}
    for v in range(ctx.n):
        rules = [r for r in snap.rules if r.device == v]
        rules.sort(key=lambda r: (r.priority, -r.rid))   # ascending precedence
        lines, rank = [], 0
        for r in rules:
            if r.is_table_miss:
                lines.append("priority=0,actions=drop"); continue
            rank += 1
            match = ""
            if r.match_lits:
                mask = val = 0
                for bit, x in r.match_lits:
                    mask |= 1 << bit; val |= x << bit
                match = f",dl_src={mac(val)}/{mac(mask)}"
            if r.port == DROP or (v, r.port) not in live:
                act = "drop"
            else:
                cmask = cval = 0
                for i, e in enumerate(r.rewrite):
                    if e[0] == "const":
                        cmask |= 1 << i; cval |= e[1] << i
                act = ""
                if cmask:
                    act = f"set_field:{mac(cval)}/{mac(cmask)}->eth_src,"
                act += f"output:{out_port(v, r.port)}"
            lines.append(f"priority={rank}{match},actions={act}")
        flows[v] = lines
    return flows


# ------------------------------------------------------------------ OVS I/O
def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def ovs_up() -> bool:
    return (shutil.which("ovs-vsctl") is not None
            and run(["ovs-vsctl", "--timeout=3", "show"]).returncode == 0)


def install(ctx, snap):
    argv, live = compile_topology(ctx, snap)
    r = run(["ovs-vsctl", "--timeout=20"] + argv[1:])
    if r.returncode != 0:
        raise RuntimeError(f"ovs-vsctl failed: {r.stderr.strip()[:300]}")
    for v, lines in compile_flows(ctx, snap, live).items():
        run(["ovs-ofctl", "-O", OFV, "del-flows", bridge(v)])
        r = run(["ovs-ofctl", "-O", OFV, "add-flows", bridge(v), "-"],
                input="\n".join(lines) + "\n")
        if r.returncode != 0:
            raise RuntimeError(f"add-flows {bridge(v)} failed: {r.stderr.strip()[:300]}")


def teardown(ctx):
    argv = []
    for v in range(ctx.n):
        argv += ["--", "--if-exists", "del-br", bridge(v)]
    run(["ovs-vsctl", "--timeout=20"] + argv[1:])


def trace(v: int, header: int):
    """Returns ([(device, matched priority), ...], loop_cut)."""
    r = run(["ovs-appctl", "ofproto/trace", bridge(v),
             f"in_port=LOCAL,dl_src={mac(header)}"])
    if r.returncode != 0:
        raise RuntimeError(f"ofproto/trace failed: {r.stderr.strip()[:300]}")
    out = r.stdout
    hops = []
    for sec in re.split(r'^(?=bridge\("xs)', out, flags=re.M):
        m = re.match(r'bridge\("xs(\d+)"\)', sec)
        if not m: continue
        pm = re.search(r"^\s*\d+\. .*?priority (\d+)", sec, re.M)
        hops.append((int(m.group(1)), int(pm.group(1)) if pm else None))
    cut = DEPTH_MARK in out
    if cut and hops and hops[-1][1] is None:
        hops.pop()          # the section in which OVS gave up has no matched flow
    return hops, cut


# -------------------------------------------------------------- comparison
def oracle_path(ctx, snap, z0, ranks, max_hops):
    """[(device, rank of the selected rule)] from hop-by-hop forwarding;
    also whether the packet reached the sink within max_hops."""
    z, path = z0, []
    for _ in range(max_hops):
        if z[1] == ctx.sink:
            return path, True
        z_succ, _, r = oracle.step(ctx, snap, z)
        path.append((z[1], ranks[(z[1], r.rid)]))
        z = z_succ
    return path, z[1] == ctx.sink


def compare_packet(ctx, snap, z0, ranks):
    hops, looped = trace(z0[1], z0[0])
    if looped:
        path, ended = oracle_path(ctx, snap, z0, ranks, len(hops))
        ok = (not ended) and path[:len(hops)] == hops
    else:
        path, ended = oracle_path(ctx, snap, z0, ranks, len(hops) + 2)
        ok = ended and path == hops
    return ok, {"loop_cut_by_ovs": looped, "ovs": hops[:10], "oracle": path[:10],
                "oracle_ended": ended}


def build_scenarios(rng, per_class, max_attempts=400):
    out = []
    for fault in generator.FAULT_CLASSES:
        got = 0
        for _ in range(per_class * max_attempts):
            if got >= per_class: break
            b = rng.choice([4, 6, 8])
            n_dev = rng.randint(3, 6)
            ctx, link, physical = generator.random_topology(rng, b, n_dev)
            rules = generator.random_rules(rng, ctx, per_device=3)
            clean = generator.snapshot(ctx, rules, link, physical)
            S = generator.source_set(ctx, rng, ingress=1)
            inst = generator.make_fault_instance(rng, ctx, clean, S, fault)
            if inst is None: continue
            mut, intent, _ = inst
            if not representable(mut, b): continue
            out.append((fault, ctx, mut, intent)); got += 1
        if got < per_class:
            raise RuntimeError(f"only {got}/{per_class} OVS-representable scenarios for {fault}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--per-class", type=int, default=6,
                    help="scenarios per fault class (8 classes x 6 = 48)")
    ap.add_argument("--packets", type=int, default=64,
                    help="max source states traced per scenario")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the compiled OVS configuration, do not call OVS")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    generator.configure(ovs_subset=True, rewrite_prob=0.5)
    rng = random.Random(args.seed)
    scenarios = build_scenarios(rng, args.per_class)

    if args.dry_run:
        for fault, ctx, snap, intent in scenarios[:2]:
            _, live = compile_topology(ctx, snap)
            print(f"== {fault}  b={ctx.b} devices={ctx.n}")
            for v, lines in compile_flows(ctx, snap, live).items():
                print(f"  {bridge(v)}:"); [print("    " + l) for l in lines]
        return 0

    if not ovs_up():
        res = {"skipped": True, "reason": "ovs-vswitchd not reachable "
               "(run supplementary/start_ovs_userspace.sh)"}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(res, indent=2))
        print(f"[OVS] skipped: {res['reason']}")
        return 0

    per_class, mismatches, n_pk = Counter(), [], 0
    per_class_bad = Counter()
    for k, (fault, ctx, snap, intent) in enumerate(scenarios):
        install(ctx, snap)
        ranks = rank_map(ctx, snap)
        try:
            S = list(intent.S)
            rng.shuffle(S)
            for z0 in S[:args.packets]:
                ok, info = compare_packet(ctx, snap, z0, ranks)
                n_pk += 1; per_class[fault] += 1
                if not ok:
                    per_class_bad[fault] += 1
                    mismatches.append({"scenario": k, "fault": fault,
                                       "z0": list(z0), **info})
        finally:
            teardown(ctx)

    ver = run(["ovs-vswitchd", "--version"]).stdout.splitlines()[:1]
    res = {"skipped": False, "ovs": ver, "n_scenarios": len(scenarios),
           "n_packets": n_pk, "n_mismatch": len(mismatches),
           "packets_per_class": dict(per_class), "mismatch_per_class": dict(per_class_bad),
           "mismatches": mismatches[:50]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(res, indent=2))
    print(f"[OVS] {ver[0] if ver else ''}: scenarios={len(scenarios)} "
          f"packets={n_pk} mismatches={len(mismatches)}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
__EXP1_EOF_13__

# ---- supplementary/start_ovs_userspace.sh
cat > supplementary/start_ovs_userspace.sh <<'__EXP1_EOF_14__'
#!/usr/bin/env bash
# Start ovsdb-server + ovs-vswitchd with the userspace (netdev) datapath.
# No kernel module and no Mininet needed.  Run as root (or with sudo).
# Idempotent: does nothing if ovs-vswitchd already answers.
set -euo pipefail
if ovs-vsctl --timeout=3 show >/dev/null 2>&1; then
  echo "OVS already running: $(ovs-vswitchd --version | head -1)"; exit 0
fi
mkdir -p /var/run/openvswitch /var/log/openvswitch /etc/openvswitch
[ -f /etc/openvswitch/conf.db ] || \
  ovsdb-tool create /etc/openvswitch/conf.db /usr/share/openvswitch/vswitch.ovsschema
ovsdb-server --remote=punix:/var/run/openvswitch/db.sock \
  --remote=db:Open_vSwitch,Open_vSwitch,manager_options \
  --pidfile --detach --log-file
ovs-vsctl --no-wait init
ovs-vswitchd --pidfile --detach --log-file
sleep 2
ovs-vsctl --timeout=5 show >/dev/null && echo "OVS started: $(ovs-vswitchd --version | head -1)"
__EXP1_EOF_14__

# ---- README.md
cat > README.md <<'__EXP1_EOF_15__'
# Experiment 1 --- Semantic Consistency (RQ1)

Primary claim, checked pointwise on every state of X:

    f_DSRVM(z) == f_oracle(z)   on clean states, on mutated states,
                                and after every runtime event.

## Scope (what the generator actually produces)

* Matches: a disjunction of conjunctive cubes (`--dnf-prob`, default 0.25 of
  the rules get 1-2 extra cubes), i.e. general Boolean predicates in DNF.
* Rewrites: per-bit `{const, var, not}` (`--rewrite-prob`, default 0.25 of the
  rules get 1-2 non-identity bits).
* Trace predicates: `{reach, reach_avoid, loop_free, blackhole_free, any}`.
* Local constraints: `{not_next_hop, not_port, forbid_header, preserve_bits}`.
* Equal-priority overlapping rules: the **lower rule id wins** (the model's
  "fixed deterministic tie-breaker"; state this in the paper).
* Source set: all headers at the ingress device, minus headers whose clean trace
  is a single hop (needed so the clean state satisfies the intent); the report
  prints the retained fraction.

`--dnf-prob 0 --rewrite-prob 0` reproduces the old conjunctive/identity fragment.

## Layout

    common.py        types, Boolean polynomials (bitmask evaluation), constraints
    dsrvm.py         DSRVM: effective matches, forwarding, Phi_t (pointwise), checks
    oracle.py        independent procedural hop-by-hop simulator
    generator.py     topologies, rules, intents, fault mutations, runtime events
    checks.py        pointwise f comparison, witness replay, verdict comparison
    invariants.py    disjointness, sum = chi, Phi_t encoding, update locality
    partA.py         fault-directed tests (+ static-topology isolation)
    partB.py         runtime-transition tests
    table_miss.py    deterministic table-miss test
    selftest.py      injects known bugs into DSRVM; the harness must catch them
    report.py        report.md + table_partA.tex (exit status 1 on any failure)
    run_exp1.sh      orchestrator
    supplementary/
        ovs_crosscheck.py        oracle vs Open vSwitch (ofproto/trace)
        start_ovs_userspace.sh   starts OVS with the userspace datapath

## Running

    ./run_exp1.sh --quick                # about a minute
    ./run_exp1.sh --jobs 4               # full run, 5 seeds, 4 in parallel
    ./run_exp1.sh --ovs                  # + OVS cross-check (root, OVS installed)

Full-size numbers per seed on one core: Part A (200 instances) about 2 min,
Part B (50 x 20 events) a few minutes.  Everything is deterministic given
`--seed` and the generator flags.

## What the checks do

Part A (per class: exact quota of accepted instances)
* pointwise f equality, clean and mutated snapshot;
* verdict agreement (validity and violation kind) and witness replay in the
  oracle (local witness: oracle selects the same rule and the constraint is
  violated; trace witness: identical state sequence and the predicate fails);
* invariants on the mutated state: per-device disjointness, sum of effective
  matches = chi_v, Phi_t(z, f(z)) = 1 with exactly one contributing rule, and
  exhaustive Phi_t = chi_R over the valid space when b <= 4;
* static-topology isolation on the SAME instances (link state frozen to the
  clean topology): violations it misses are counted per class;
* every mutation must be effective for the intent's source set; classes with a
  transition-local constraint additionally require the violation to lie on a
  trace from S.

Part B
* the initial state is compared too; a disagreement there is recorded, never
  used to discard the scenario;
* after each event: f equality, verdicts, witness replay, update locality
  (f unchanged outside the safe set U(e)), invariants;
* intents of all seven kinds; modify events change port, priority, rewrite
  or match; N_B,state counts the initial state plus all post-event states.

## Harness self-test

`selftest.py` monkey-patches 11 plausible DSRVM bugs (ignored priority, flipped
tie-break, missing shadowing, first-cube-only matches, `not` read as `var`,
link state ignored, table-miss to a device, loops reported as drops, a
rewritten bit ignored, a Phi_t that ignores the port, a local check that only
inspects the first rule per device) and requires every one to be flagged while
the unmodified DSRVM raises nothing.

## OVS cross-check (supplementary)

Not Mininet: one OVS bridge per device, one patch-port pair per live directed
link, userspace datapath.  Header bit i is bit i of `eth_src`.  The generator
runs in its OVS-representable subset (conjunctive masked matches, constant
set-field rewrites).  For sampled source states the hop sequence, the rule
matched at each hop (via its priority), and loop vs. termination are compared
with the oracle.  OVS's "Final flow" is not used because it only reflects the
last bridge.  Mutating the oracle (flipped tie-break, ignored rewrite bit) makes
the cross-check fail, as it should.
__EXP1_EOF_15__

# ---- CHANGES.md
cat > CHANGES.md <<'__EXP1_EOF_16__'
# Changes relative to the original bundle

## Bugs / methodology gaps fixed
1. **Part A never finished.** `invariants.check_encoding` expanded Phi_t into an
   explicit polynomial (2^(b+m+q) monomials per rule). Phi_t is now evaluated
   pointwise (algebraically the same expression); the expanded form is kept in
   `dsrvm.phi_encoding` only for cross-validation at tiny b.
2. **Tie-break mismatch.** Equal-priority overlapping rules were resolved with
   the lower rid in DSRVM but the higher rid in the oracle, so the two
   implementations disagreed on clean states. Oracle aligned; documented.
3. **Part B silently discarded** scenarios whose initial DSRVM/oracle
   forwarding disagreed (rejection on the quantity under test). Now recorded.
4. **Mutation and intent used different source sets** in Part A (intent drew its
   own random ingress), so most mutations were irrelevant to the intent and
   acceptance was very low. The intent is now built on the same source set and
   mutations are drawn from `intent.S`.
5. **Loop and rewrite classes could not be generated** (0 accepted in the
   original). Loop: close a cycle on a clean trace (exact-match rule that
   rewrites the header back to an earlier hop's state). Rewrite: with S = all
   headers and identity rewrites every header is already a legal successor, so
   a forbidden-header cube cannot exist; replaced by a `preserve_bits`
   constraint on bits the clean network never rewrites.
6. Waypoint / wrong-next-hop mutations now search for an on-path device that
   has a link to the target; link-failure no longer picks already-dead links.
7. Effectiveness gate for local-constraint classes: the violation must lie on a
   trace from S (as stated in the methodology), not anywhere in X.

## Coverage added
* Rewrites other than identity in clean networks and in runtime events.
* General Boolean matches (OR of cubes).
* Intent kinds in Part B (was `reach` only); modify events change port,
  priority, rewrite or match (was port only).
* Locality and invariants now run for every b (was b <= 6 / skipped at b = 8).
* Witness replay in Part B (was Part A only).
* Static-topology isolation runs inside Part A on the same instances.

## New
* `selftest.py` (bug injection), real `supplementary/ovs_crosscheck.py`
  (was a stub that computed nothing), `report.py` writes `table_partA.tex`
  and the N_A / N_B / N_B,state / N_B,event headline, `run_exp1.sh --jobs/--ovs`,
  non-zero exit status on any failure, bitmask polynomial evaluation (about 2x).

## Removed
* `Exp1/generator.py` (an 80-line stray copy of `random_effective_event`).
* `supplementary/static_topology.py` (superseded by the Part A integration).
* `generator.random_event` (legacy generator that could emit no-op events).
__EXP1_EOF_16__

chmod +x run_exp1.sh supplementary/start_ovs_userspace.sh
cd ..
rm -f exp1_bundle.zip
if command -v zip >/dev/null 2>&1; then zip -qr exp1_bundle.zip exp1; else python3 -c "import shutil; shutil.make_archive('exp1_bundle', 'zip', '.', 'exp1')"; fi
echo "Created $ROOT/exp1 and $ROOT/exp1_bundle.zip"
