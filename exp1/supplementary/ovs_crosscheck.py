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
