#!/usr/bin/env python3
"""Run the bundled DSRVM prototype on destination-prefix workloads."""

import argparse
import hashlib
from ipaddress import IPv4Address, IPv4Network, summarize_address_range
import json
from pathlib import Path
import platform
import resource
import statistics
import sys
from time import perf_counter_ns

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXP1_CANDIDATES = (
    _PROJECT_ROOT / "exp1",
    _PROJECT_ROOT / "Exp1" / "exp1_bundle" / "exp1",
)
for _exp1_path in _EXP1_CANDIDATES:
    if (_exp1_path / "common.py").is_file():
        sys.path.insert(0, str(_exp1_path))
        break
else:
    raise ImportError(
        "Could not locate Exp1 modules. Expected exp1/ or "
        "Exp1/exp1_bundle/exp1/ beside exp2/."
    )

from common import Context, DROP, Rule, Snapshot, identity_rewrite, with_table_miss
from dsrvm import effective_matches, forwarding, trace_of
from incremental import CumulativeModel, IPV4_END


class PacketClassContext(Context):
    def __init__(self, names, ports, count):
        super().__init__(max(1, (count - 1).bit_length()), names, ports)
        self.count = count

    def all_states(self):
        for header in range(self.count):
            for device in self.dsink:
                yield header, device


def read_rule(raw, devices, ports):
    if set(raw) != {"id", "device", "prefix", "out"}:
        raise ValueError("rule requires id, device, prefix and out")
    rule_id = raw["id"]
    if type(rule_id) is not int or rule_id < 0:
        raise ValueError("rule IDs must be nonnegative integers")
    device = devices[raw["device"]]
    port = DROP if raw["out"] is None else ports[device][raw["out"]]
    return rule_id, (device, IPv4Network(raw["prefix"]), port)


def prepare(workload):
    names = workload["devices"]
    if not names or len(set(names)) != len(names):
        raise ValueError("provide a nonempty list of unique devices")
    devices = {name: index for index, name in enumerate(names)}
    port_names = [[] for _ in names]
    for link in workload["links"]:
        src, dst = devices[link["src"]], devices[link["dst"]]
        port = link["port"]
        if not isinstance(port, str) or not port or port in port_names[src]:
            raise ValueError(f"invalid or duplicate output port on {names[src]}")
        port_names[src].append(port)
    port_context = Context(1, names, port_names)
    links = {
        (devices[link["src"]], port_context.port_of[devices[link["src"]], link["port"]]):
            devices[link["dst"]]
        for link in workload["links"]
    }
    ports = [{name: port_context.port_of[index, name] for name in names_at_device}
             for index, names_at_device in enumerate(port_names)]
    initial = {}
    for raw in workload["rules"]:
        rule_id, rule = read_rule(raw, devices, ports)
        if rule_id in initial:
            raise ValueError(f"duplicate rule ID {rule_id}")
        initial[rule_id] = rule

    updates = []
    active = set(initial)
    for event in workload.get("updates", []):
        operation = event["op"]
        if operation == "remove" and set(event) == {"op", "id"}:
            rule_id, replacement = event["id"], None
            if type(rule_id) is not int or rule_id not in active:
                raise ValueError(f"cannot remove missing rule {rule_id}")
            active.remove(rule_id)
        elif operation in {"add", "replace"} and set(event) == {"op", "rule"}:
            rule_id, replacement = read_rule(event["rule"], devices, ports)
            if (rule_id in active) != (operation == "replace"):
                raise ValueError(f"cannot {operation} rule {rule_id}")
            active.add(rule_id)
        else:
            raise ValueError(f"invalid rule update {event}")
        updates.append((operation, rule_id, replacement))
    return names, port_names, links, initial, updates


def class_cubes(first, past_last, width):
    """Cover a contiguous interval of class IDs with aligned binary blocks."""
    blocks = summarize_address_range(IPv4Address(first), IPv4Address(past_last - 1))
    return tuple(
        tuple((bit, (int(block.network_address) >> bit) & 1)
              for bit in range(32 - block.prefixlen, width))
        for block in blocks
    )


def build_model(names, ports, links, rules):
    ranges = {prefix: (int(prefix.network_address), int(prefix.broadcast_address) + 1)
              for _, prefix, _ in rules.values()}
    boundaries = sorted({0, IPV4_END} | {address for bounds in ranges.values() for address in bounds})
    indices = {address: index for index, address in enumerate(boundaries)}
    context = PacketClassContext(names, ports, len(boundaries) - 1)
    rewrite = identity_rewrite(context.b)
    matches = {prefix: class_cubes(indices[start], indices[end], context.b)
               for prefix, (start, end) in ranges.items()}
    encoded = []
    for rule_id, (device, prefix, port) in rules.items():
        first, *rest = matches[prefix]
        encoded.append(Rule(rule_id, device, first, rewrite, port, prefix.prefixlen,
                            match_alt=tuple(rest)))
    snapshot = Snapshot(with_table_miss(context, encoded), links)
    effective = effective_matches(context, snapshot)
    return context, boundaries, forwarding(context, snapshot, effective)


def verify(track, context, boundaries, model):
    ranges = []
    for header, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
        observations = []
        for source in range(context.n):
            states, _, outcome = trace_of(context, model, (header, source), set())
            if track == "reach":
                destinations = sorted({device for _, device in states if device != source
                                       and device != context.sink})
                observations.extend([context.devices[source], context.devices[destination]]
                                    for destination in destinations)
            elif outcome == "loop":
                observations.append(context.devices[source])
        observations.sort()
        if ranges and ranges[-1]["observations"] == observations:
            ranges[-1]["end_exclusive"] = end
        else:
            ranges.append({"start": start, "end_exclusive": end,
                           "observations": observations})
    return ranges


def milliseconds(start, end):
    return (end - start) / 1_000_000


def audit_updates(prepared):
    names, _, links, initial, updates = prepared
    model = CumulativeModel(names, links, initial)
    return [model.apply(update, audit=True) for update in updates]


def run_once(prepared, track, *, engine="incremental", format_verdict=None):
    names, ports, links, initial, updates = prepared
    cumulative = None
    rules = initial.copy()
    samples = []
    for index, update in enumerate([None, *updates]):
        delivered = perf_counter_ns()
        event = "initial" if update is None else update[0]
        if engine in ("incremental", "interval"):
            if update is None:
                cumulative = CumulativeModel(names, links, initial, selective=engine == "incremental")
            else:
                cumulative.apply(update)
            built = perf_counter_ns()
            verdict = cumulative.verdict(track)
            rule_count = len(cumulative.rules)
            class_count = len(cumulative.classes)
        elif engine == "rebuild":
            if update is not None:
                _, rule_id, replacement = update
                if replacement is None:
                    del rules[rule_id]
                else:
                    rules[rule_id] = replacement
            context, boundaries, model = build_model(names, ports, links, rules)
            built = perf_counter_ns()
            verdict = verify(track, context, boundaries, model)
            rule_count = len(rules)
            class_count = len(boundaries) - 1
        else:
            raise ValueError(f"unknown DSRVM engine {engine}")
        if format_verdict is not None:
            verdict = format_verdict(verdict)
        checked = perf_counter_ns()
        samples.append({
            "index": index,
            "event": event,
            "rule_count": rule_count,
            "packet_classes": class_count,
            "build_ms": milliseconds(delivered, built),
            "verification_ms": milliseconds(built, checked),
            "update_to_verdict_ms": milliseconds(delivered, checked) if index else None,
            "verdict": verdict,
        })
    return samples


def summarize(samples):
    if not samples:
        return None
    samples = sorted(samples)
    return {
        "count": len(samples),
        "median_ms": statistics.median(samples),
        "p95_ms": samples[(95 * len(samples) + 99) // 100 - 1],
        "p99_ms": samples[(99 * len(samples) + 99) // 100 - 1],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", type=Path)
    parser.add_argument("--track", choices=("reach", "loop"), required=True)
    parser.add_argument("--engine", choices=("incremental", "interval", "rebuild"),
                        default="incremental")
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    args = parser.parse_args()
    if args.repeats < 1 or args.warmups < 0:
        parser.error("repeats must be positive and warmups must be nonnegative")
    try:
        workload_bytes = args.workload.read_bytes()
        prepared = prepare(json.loads(workload_bytes))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(f"invalid workload: {error}")

    for _ in range(args.warmups):
        run_once(prepared, args.track, engine=args.engine)
    verdicts = None
    timing = []
    for _ in range(args.repeats):
        run = run_once(prepared, args.track, engine=args.engine)
        current_verdicts = [sample.pop("verdict") for sample in run]
        if verdicts is None:
            verdicts = current_verdicts
        elif current_verdicts != verdicts:
            raise RuntimeError("verdict changed between repetitions")
        timing.append(run)
    peak_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        peak_rss //= 1024
    result = {
        "tool": "DSRVM",
        "engine": args.engine,
        "track": args.track,
        "workload_sha256": hashlib.sha256(workload_bytes).hexdigest(),
        "host": {"platform": platform.platform(), "python": platform.python_version(),
                 "machine": platform.machine()},
        "device_count": len(prepared[0]),
        "warmups": args.warmups,
        "peak_process_rss_kib": peak_rss,
        "initial_build": summarize([run[0]["build_ms"] for run in timing]),
        "initial_verification": summarize([run[0]["verification_ms"] for run in timing]),
        "update_to_verdict": summarize([sample["update_to_verdict_ms"]
                                        for run in timing for sample in run[1:]]),
        "runs": timing,
        "verdicts": verdicts,
    }
    json.dump(result, sys.stdout, indent=2)
    print()


if __name__ == "__main__":
    main()
