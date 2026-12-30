#!/usr/bin/env python3
"""Expand each fat-tree destination /24 into multiple equivalent-action prefixes.

The topology and next-hop choices are unchanged.  Each edge destination is
represented by ``prefixes_per_edge`` disjoint subprefixes, and each original
forwarding rule is cloned over those subprefixes.  The additional prefix
classes therefore increase K while deliberately preserving repeated local
actions, which is the workload structure FEC aggregation is designed to use.
"""

from __future__ import annotations

import argparse
import copy
import ipaddress
import json
from pathlib import Path


def expand_prefixes(workload: dict, prefixes_per_edge: int) -> dict:
    """Return a deep-copied workload with every destination prefix subdivided.

    The multiplicity must be a power of two so that every original prefix can
    be partitioned into equal-length, non-overlapping CIDR subprefixes.
    Original rule IDs are retained for subprefix zero; new IDs are allocated
    above every ID used by either the initial rules or an ``add`` update.
    Existing updates are redirected to subprefix zero, preserving their
    original meaning and event count.
    """
    if prefixes_per_edge < 1 or prefixes_per_edge & (prefixes_per_edge - 1):
        raise ValueError("prefixes_per_edge must be a positive power of two")

    result = copy.deepcopy(workload)
    bits = prefixes_per_edge.bit_length() - 1

    reserved_ids = [int(rule["id"]) for rule in result.get("rules", [])]
    for batch in result.get("event_batches", []):
        for operation in batch.get("updates", []):
            rule = operation.get("rule")
            if rule is not None:
                reserved_ids.append(int(rule["id"]))
    next_rule_id = max(reserved_ids, default=0) + 1

    expanded_rules = []
    for original in result.get("rules", []):
        network = ipaddress.IPv4Network(original["prefix"], strict=True)
        new_prefix = network.prefixlen + bits
        if new_prefix > 32:
            raise ValueError(
                "cannot split {} into {} subprefixes".format(
                    network, prefixes_per_edge
                )
            )
        subnets = list(network.subnets(new_prefix=new_prefix))
        if len(subnets) != prefixes_per_edge:
            raise AssertionError("CIDR split did not produce the requested multiplicity")

        primary = dict(original)
        primary["prefix"] = str(subnets[0])
        expanded_rules.append(primary)
        for subnet in subnets[1:]:
            clone = dict(original)
            clone["id"] = next_rule_id
            clone["prefix"] = str(subnet)
            expanded_rules.append(clone)
            next_rule_id += 1

    result["rules"] = expanded_rules

    # All operations still update the same logical subprefix, so they retain
    # the event count, update cardinality, and batch boundaries of the base run.
    flattened = []
    for batch in result.get("event_batches", []):
        for operation in batch.get("updates", []):
            rule = operation.get("rule")
            if rule is not None:
                network = ipaddress.IPv4Network(rule["prefix"], strict=True)
                new_prefix = network.prefixlen + bits
                rule["prefix"] = str(next(network.subnets(new_prefix=new_prefix)))
            flattened.append(copy.deepcopy(operation))
    result["updates"] = flattened

    metadata = result.setdefault("metadata", {})
    metadata["prefixes_per_edge"] = prefixes_per_edge
    metadata["destination_subnets"] = int(metadata.get("destination_subnets", 0)) * prefixes_per_edge
    metadata["hosts_represented_by_edge_subnets"] = (
        int(metadata.get("hosts_represented_by_edge_subnets", 0)) * prefixes_per_edge
    )
    metadata["initial_rule_count"] = len(expanded_rules)
    metadata["workload_variant"] = "equivalent-action-prefix-multiplicity"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--prefixes-per-edge", type=int, default=1,
                        help="power of two; 1 preserves the original workload")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    # Import lazily so expand_prefixes() can be unit-tested with small fixtures.
    from fat_tree import workload as make_fat_tree_workload

    base = make_fat_tree_workload(args.k, args.seed, args.batch_size)
    expanded = expand_prefixes(base, args.prefixes_per_edge)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(expanded, indent=2) + "\n", encoding="utf-8")
    print("Wrote {} ({} prefixes per edge)".format(args.output, args.prefixes_per_edge))


if __name__ == "__main__":
    main()
