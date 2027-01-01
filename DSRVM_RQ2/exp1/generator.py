"""Instance generation for legacy and generalized finite Boolean rule semantics.

The default profile preserves the legacy fragment: DNF match cubes and
per-output-bit {const, var, not} rewrites. Optional general Boolean match and
rewrite ASTs are enabled through the corresponding generation probabilities.
The oracle and the generator share the input representation; the oracle
evaluates expressions independently of the DSRVM polynomial compiler.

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
    general_match_prob: float = 0.0
    general_rewrite_prob: float = 0.0


PROFILE = Profile()


def configure(dnf_prob: Optional[float] = None,
              rewrite_prob: Optional[float] = None,
              ovs_subset: Optional[bool] = None,
              general_match_prob: Optional[float] = None,
              general_rewrite_prob: Optional[float] = None) -> Profile:
    """Set the module-wide generation profile (call once, before generating)."""
    if dnf_prob is not None: PROFILE.dnf_prob = dnf_prob
    if rewrite_prob is not None: PROFILE.rewrite_prob = rewrite_prob
    if ovs_subset is not None: PROFILE.ovs_subset = ovs_subset
    if general_match_prob is not None: PROFILE.general_match_prob = general_match_prob
    if general_rewrite_prob is not None: PROFILE.general_rewrite_prob = general_rewrite_prob
    for name in ("dnf_prob", "rewrite_prob", "general_match_prob", "general_rewrite_prob"):
        value = getattr(PROFILE, name)
        if not 0.0 <= value <= 1.0: raise ValueError(f"{name} must be in [0,1]")
    if PROFILE.ovs_subset:
        PROFILE.dnf_prob = 0.0
        PROFILE.general_match_prob = 0.0
        PROFILE.general_rewrite_prob = 0.0
    return PROFILE


def add_cli_args(ap) -> None:
    ap.add_argument("--dnf-prob", type=float, default=None,
                    help="probability that a rule has extra OR-ed match cubes "
                         "(default 0.25; 0 = conjunctive matches only)")
    ap.add_argument("--rewrite-prob", type=float, default=None,
                    help="probability that a rule has a non-identity rewrite "
                         "(default 0.25; 0 = identity rewrites only)")
    ap.add_argument("--general-match-prob", type=float, default=None)
    ap.add_argument("--general-rewrite-prob", type=float, default=None)


def configure_from_args(args) -> Profile:
    return configure(dnf_prob=getattr(args, "dnf_prob", None),
                     rewrite_prob=getattr(args, "rewrite_prob", None),
                     general_match_prob=getattr(args, "general_match_prob", None),
                     general_rewrite_prob=getattr(args, "general_rewrite_prob", None))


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


def random_bool_expr(rng, ctx, depth=2):
    """Generate a bounded Boolean AST over header bits."""
    if depth <= 0:
        if rng.random() < 0.12: return ("const", rng.randint(0, 1))
        return ("bit", rng.randrange(ctx.b))
    op = rng.choice(("and", "or", "xor", "not", "ite"))
    if op == "not": return ("not", random_bool_expr(rng, ctx, depth - 1))
    if op == "ite":
        return ("ite", random_bool_expr(rng, ctx, depth - 1),
                random_bool_expr(rng, ctx, depth - 1),
                random_bool_expr(rng, ctx, depth - 1))
    return (op, random_bool_expr(rng, ctx, depth - 1),
            random_bool_expr(rng, ctx, depth - 1))


def is_general_rewrite_expr(expr) -> bool:
    """Whether one output-bit expression uses the generalized AST fragment.

    Legacy output expressions are exactly const/var/not with an integer bit
    index for not. Nested not expressions and all other AST operators belong
    to the generalized fragment. Keep this definition shared by Part A and B.
    """
    if not isinstance(expr, (tuple, list)) or not expr:
        return False
    op = expr[0]
    return (op not in ("const", "var", "not")
            or (op == "not" and len(expr) > 1
                and not isinstance(expr[1], int)))


def general_rewrite_output_bits(rule) -> int:
    """Count output bits of a rule whose rewrite uses generalized AST syntax."""
    return sum(1 for expr in rule.rewrite if is_general_rewrite_expr(expr))


def rule_has_general_rewrite(rule) -> bool:
    """Whether a rule has at least one generalized rewrite output bit."""
    return general_rewrite_output_bits(rule) > 0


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
    """Generate legacy rewrites plus optional general Boolean output functions."""
    rw = list(identity_rewrite(ctx.b))
    free = [i for i in range(ctx.b) if i not in avoid]
    if free and rng.random() < PROFILE.rewrite_prob:
        for i in rng.sample(free, rng.randint(1, min(2, len(free)))):
            rw[i] = random_bit_expr(rng, ctx)
    if free and not PROFILE.ovs_subset and rng.random() < PROFILE.general_rewrite_prob:
        for i in rng.sample(free, rng.randint(1, min(2, len(free)))):
            rw[i] = random_bool_expr(rng, ctx, depth=2)
    return tuple(rw)


def random_rule(rng, ctx, rid, device, port=None, priority=None,
                avoid=()) -> Rule:
    lits, alt = random_match(rng, ctx)
    expr = None
    if not PROFILE.ovs_subset and rng.random() < PROFILE.general_match_prob:
        expr = random_bool_expr(rng, ctx, depth=2)
        lits, alt = (), ()
    if port is None:
        port = rng.choice(ctx.ports_of[device]) if ctx.ports_of[device] else DROP
    if priority is None:
        priority = rng.randint(1, 10)
    return Rule(rid=rid, device=device, match_lits=lits, match_alt=alt,
                rewrite=random_rewrite(rng, ctx, avoid), port=port,
                priority=priority, match_expr=expr)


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
    """Bits whose output function is semantically the identity in every rule."""
    return tuple(
        i for i in range(ctx.b)
        if all(
            all(oracle._eval_bool_expr(r.rewrite[i], h, ctx.b) == ((h >> i) & 1)
                for h in range(1 << ctx.b))
            for r in snap.rules
        )
    )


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
            expr = None
            if not PROFILE.ovs_subset and rng.random() < PROFILE.general_match_prob:
                expr = random_bool_expr(rng, ctx, depth=2)
                lits, alt = (), ()
            if (lits, alt, expr) != (r.match_lits, r.match_alt, r.match_expr):
                return with_fields(r, match_lits=lits, match_alt=alt, match_expr=expr)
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
