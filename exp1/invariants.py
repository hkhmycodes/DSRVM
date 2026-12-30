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
