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


def bool_expr_to_poly(expr) -> Poly:
    """Compile a Boolean expression AST into its multilinear F2 polynomial."""
    if isinstance(expr, bool): return Poly.const(int(expr))
    if isinstance(expr, int):
        if expr not in (0, 1): raise ValueError(f"Boolean constants must be 0 or 1: {expr}")
        return Poly.const(expr)
    if not isinstance(expr, (tuple, list)) or not expr:
        raise ValueError(f"invalid Boolean expression: {expr!r}")
    op, *args = expr
    if op == "const" and len(args) == 1 and args[0] in (0, 1, False, True):
        return Poly.const(int(args[0]))
    if op in ("bit", "var") and len(args) == 1 and isinstance(args[0], int):
        return Poly.var(args[0])
    if op == "not" and len(args) == 1:
        child = ("bit", args[0]) if isinstance(args[0], int) else args[0]
        return bool_expr_to_poly(child).plus_one()
    if op in ("and", "or", "xor") and len(args) >= 2:
        parts = [bool_expr_to_poly(x) for x in args]
        out = parts[0]
        for part in parts[1:]:
            if op == "and": out = out * part
            elif op == "xor": out = out + part
            else: out = out + part + out * part
        return out
    if op == "ite" and len(args) == 3:
        c, t, e = (bool_expr_to_poly(x) for x in args)
        return c * t + c.plus_one() * e
    raise ValueError(f"unsupported Boolean expression: {expr!r}")


def lits_to_poly(lits: Sequence[Tuple[int, int]]) -> Poly:
    p = Poly.one()
    for bit, val in lits:
        v = Poly.var(bit)
        p = p * (v if val else v.plus_one())
    return p


def rewrite_spec_to_poly(spec: Sequence[Tuple]) -> Tuple[Poly, ...]:
    """Compile legacy or general Boolean ASTs for output-header bits."""
    return tuple(bool_expr_to_poly(e) for e in spec)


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
    match_expr: Tuple = None  # general Boolean AST; if set, supersedes DNF cubes

    def cubes(self) -> Tuple[Tuple[Tuple[int, int], ...], ...]:
        return (self.match_lits,) + tuple(self.match_alt)

    def is_conjunctive(self) -> bool:
        return self.match_expr is None and not self.match_alt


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


