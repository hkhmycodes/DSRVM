#!/usr/bin/env python3
"""Generate a deterministic k-ary fat-tree RQ2 workload.

Every edge switch represents an attached host subnet (/24). The forwarding
plane contains only switches; reaching the destination edge switch is therefore
the terminal network-level reachability event. Rules use one next hop per
(destination subnet, switch), selected from a shortest-path DAG.

The event stream contains atomic multi-device batches: blackhole/restore bursts,
a four-switch loop insertion, unrelated updates while that loop persists, and
loop removal. All updates inside a batch are applied before the coordinator
publishes the next verdict.
"""

from __future__ import annotations

import argparse
from collections import deque
from ipaddress import IPv4Address
import json
import random


def _prefix_for_edge(index: int) -> str:
    # One /24 per edge switch, with a simple deterministic allocation.
    second, third = divmod(index, 256)
    if second > 255:
        raise ValueError("edge-switch count exceeds 10.255.255.0/24")
    return f"10.{second}.{third}.0/24"


def _fat_tree(k: int):
    if k < 4 or k % 2:
        raise ValueError("k must be an even integer >= 4 for the loop workload")
    half = k // 2
    edges = [f"edge-{pod}-{idx}" for pod in range(k) for idx in range(half)]
    aggs = [f"agg-{pod}-{idx}" for pod in range(k) for idx in range(half)]
    cores = [f"core-{group}-{idx}" for group in range(half) for idx in range(half)]
    devices = edges + aggs + cores
    neighbors = {device: set() for device in devices}
    links = []

    def connect(a, b):
        for src, dst in ((a, b), (b, a)):
            neighbors[src].add(dst)
            links.append({"src": src, "port": dst, "dst": dst})

    # Edge-aggregation links within each pod.
    for pod in range(k):
        for edge_idx in range(half):
            edge = f"edge-{pod}-{edge_idx}"
            for agg_idx in range(half):
                connect(edge, f"agg-{pod}-{agg_idx}")

    # Each aggregation group connects to its corresponding core group.
    for pod in range(k):
        for agg_idx in range(half):
            agg = f"agg-{pod}-{agg_idx}"
            for core_idx in range(half):
                connect(agg, f"core-{agg_idx}-{core_idx}")

    types = {}
    types.update({name: "edge" for name in edges})
    types.update({name: "aggregation" for name in aggs})
    types.update({name: "core" for name in cores})
    return devices, edges, aggs, cores, neighbors, links, types


def _shortest_path_rules(devices, edges, neighbors):
    rules = []
    rule_lookup = {}
    original_lookup = {}
    next_rule_id = 1
    prefixes = {}

    for edge_index, destination in enumerate(edges):
        prefix = _prefix_for_edge(edge_index)
        prefixes[destination] = prefix
        distance = {destination: 0}
        pending = deque([destination])
        while pending:
            current = pending.popleft()
            for neighbor in sorted(neighbors[current]):
                if neighbor not in distance:
                    distance[neighbor] = distance[current] + 1
                    pending.append(neighbor)

        for device in devices:
            if device == destination:
                continue
            closer = sorted(n for n in neighbors[device]
                            if distance[n] < distance[device])
            if not closer:
                raise AssertionError(f"no shortest-path next hop: {device}->{destination}")
            rule = {"id": next_rule_id, "device": device,
                    "prefix": prefix, "out": closer[0]}
            rules.append(rule)
            rule_lookup[(destination, device)] = rule
            original_lookup[(destination, device)] = dict(rule)
            next_rule_id += 1

    return rules, rule_lookup, original_lookup, prefixes, next_rule_id


def _choose_impact_updates(edges, devices, edge_types, rule_lookup,
                           original_lookup, rng, batch_size, excluded):
    candidates = [edge for edge in edges if edge != excluded]
    if batch_size > len(candidates):
        raise ValueError(
            f"batch_size={batch_size} exceeds {len(candidates)} non-loop destination subnets")
    destinations = rng.sample(candidates, batch_size)

    # Spread the changes across edge, aggregation, and core devices, without
    # allowing two updates in the same batch to contend for one device.
    by_type = {
        kind: [d for d in devices if edge_types[d] == kind]
        for kind in ("edge", "aggregation", "core")
    }
    for group in by_type.values():
        rng.shuffle(group)
    chosen_devices = []
    for i in range(batch_size):
        preferred = ("edge", "aggregation", "core")[i % 3]
        choices = [d for d in by_type[preferred] if d not in chosen_devices
                   and d != destinations[i]]
        if not choices:
            choices = [d for d in devices if d not in chosen_devices
                       and d != destinations[i]]
        if not choices:
            raise ValueError("could not select distinct devices for update batch")
        chosen_devices.append(choices[0])

    drop_batch, restore_batch = [], []
    for destination, device in zip(destinations, chosen_devices):
        original = original_lookup[(destination, device)]
        drop_batch.append({"op": "replace", "rule": {
            **original, "out": None
        }})
        restore_batch.append({"op": "replace", "rule": dict(original)})
    return drop_batch, restore_batch


def _loop_batches(k, edges, rule_lookup, original_lookup, next_rule_id):
    """Create a deterministic four-switch forwarding cycle in pod zero."""
    edge0 = "edge-0-0"
    edge1 = "edge-0-1"
    agg0 = "agg-0-0"
    agg1 = "agg-0-1"
    cycle = [edge0, agg0, edge1, agg1]
    destination = edge0
    desired = {
        edge0: agg0,
        agg0: edge1,
        edge1: agg1,
        agg1: edge0,
    }
    insert_by_device, restore_by_device = {}, {}
    new_rule_id = next_rule_id

    for device in cycle:
        target = desired[device]
        if device == destination:
            added = {"id": new_rule_id, "device": device,
                     "prefix": _prefix_for_edge(edges.index(destination)),
                     "out": target}
            insert_by_device[device] = {"op": "add", "rule": added}
            restore_by_device[device] = {"op": "remove", "id": new_rule_id}
            new_rule_id += 1
        else:
            original = original_lookup[(destination, device)]
            if original["out"] != target:
                insert_by_device[device] = {
                    "op": "replace", "rule": {**original, "out": target}
                }
                restore_by_device[device] = {
                    "op": "replace", "rule": dict(original)
                }

    # APKeep models ingress ports and excludes forwarding back out the port
    # on which a packet arrived. DSRVM's current state abstraction is
    # device/class based and therefore also labels those immediate U-turns
    # as cycles. Order the primitive edits so no such transient U-turn is
    # created: first redirect edge-0-1, then agg-0-0, and finally add
    # edge-0-0->agg-0-0 to close the intended four-switch cycle.
    insert_order = [edge1, agg0, edge0]
    restore_order = list(reversed(insert_order))
    if set(insert_by_device) != set(insert_order):
        raise AssertionError(
            "expected the loop workload to modify edge-0-1, agg-0-0, and edge-0-0"
        )
    insert = [insert_by_device[device] for device in insert_order]
    restore = [restore_by_device[device] for device in restore_order]
    if len(insert) < 2:
        raise AssertionError("loop insertion did not change enough switch rules")
    return insert, restore, destination


def workload(k: int, seed: int = 1, batch_size: int = 4):
    devices, edges, aggs, cores, neighbors, links, types = _fat_tree(k)
    if batch_size < 1:
        raise ValueError("batch_size must be positive")
    rng = random.Random(seed)
    rules, rule_lookup, original_lookup, prefixes, next_rule_id = _shortest_path_rules(
        devices, edges, neighbors)

    loop_insert, loop_remove, loop_destination = _loop_batches(
        k, edges, rule_lookup, original_lookup, next_rule_id)
    drop_batch, restore_batch = _choose_impact_updates(
        edges, devices, types, rule_lookup, original_lookup, rng,
        batch_size, excluded=loop_destination)
    unrelated_drop, unrelated_restore = _choose_impact_updates(
        edges, devices, types, rule_lookup, original_lookup, rng,
        batch_size, excluded=loop_destination)

    batches = [
        {"id": "impact-drop", "kind": "multi-device-blackhole",
         "updates": drop_batch},
        {"id": "impact-restore", "kind": "multi-device-restore",
         "updates": restore_batch},
        {"id": "loop-insert", "kind": "positive-loop-insertion",
         "updates": loop_insert},
        {"id": "unrelated-update", "kind": "unrelated-batch-during-loop",
         "updates": unrelated_drop},
        {"id": "unrelated-restore", "kind": "unrelated-restore-during-loop",
         "updates": unrelated_restore},
        {"id": "loop-remove", "kind": "positive-loop-removal",
         "updates": loop_remove},
    ]

    flattened = [update for batch in batches for update in batch["updates"]]
    undirected_links = len(links) // 2
    hosts = k ** 3 // 4
    metadata = {
        "topology": "k-ary-fat-tree",
        "k": k,
        "switches": len(devices),
        "edge_switches": len(edges),
        "aggregation_switches": len(aggs),
        "core_switches": len(cores),
        "hosts_represented_by_edge_subnets": hosts,
        "undirected_switch_links": undirected_links,
        "directed_switch_links": len(links),
        "destination_subnets": len(edges),
        "seed": seed,
        "impact_batch_size": batch_size,
        "loop_destination_edge": loop_destination,
        "loop_update_order": (
            "ingress-safe: redirect edge-0-1, redirect agg-0-0, then add "
            "edge-0-0; restore in inverse dependency order"
        ),
        "forwarding_fragment": "single-table, one next hop, destination-prefix, unchanged headers, fixed links",
    }
    return {
        "schema_version": 2,
        "metadata": metadata,
        "devices": devices,
        "device_types": types,
        "destination_edges": edges,
        "links": links,
        "rules": rules,
        "event_batches": batches,
        # Kept for compatibility with the original single-event Experiment 2 runner.
        "updates": flattened,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, required=True, help="even fat-tree parameter, >= 4")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=4,
                        help="number of independent prefix/device updates per burst")
    parser.add_argument("--output", type=argparse.FileType("w"), default="-")
    args = parser.parse_args()
    try:
        obj = workload(args.k, args.seed, args.batch_size)
    except ValueError as error:
        parser.error(str(error))
    json.dump(obj, args.output, indent=2)
    args.output.write("\n")


if __name__ == "__main__":
    main()
