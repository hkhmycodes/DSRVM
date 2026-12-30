#!/usr/bin/env python3
"""Export a DSRVM sequential single-next-hop trace into Tulkun's config format.

Only the supported fragment is accepted:
- fixed undirected switch topology;
- one IPv4 destination prefix per edge switch;
- one next hop per forwarding rule;
- no header rewrite, ACL, NAT, or multipath actions;
- sequential workload events containing only add/remove operations.

The generated DPVNet contains only edge-to-edge reachability invariants, matching
DSRVM's reachability source/destination scope. The path-length bound is chosen
large enough to include every simple path in the finite topology.
"""

from __future__ import annotations

import argparse
import hashlib
from ipaddress import ip_network
import json
from pathlib import Path
import sys

EXP2_ROOT = Path(__file__).resolve().parents[3] / "exp2"
if str(EXP2_ROOT) not in sys.path:
    sys.path.insert(0, str(EXP2_ROOT))

from fat_tree import _prefix_for_edge  # noqa: E402


def _write(path: Path, lines):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def _validate_and_index(workload):
    devices = list(workload["devices"])
    endpoints = list(workload["destination_edges"])
    if len(devices) != len(set(devices)):
        raise ValueError("device names are not unique")
    if len(endpoints) != len(set(endpoints)) or not set(endpoints) <= set(devices):
        raise ValueError("destination_edges must be unique member devices")

    links_by_pair = {}
    for link in workload["links"]:
        src, dst = link["src"], link["dst"]
        if src not in devices or dst not in devices or src == dst:
            raise ValueError(f"invalid topology link: {link}")
        key = tuple(sorted((src, dst)))
        links_by_pair.setdefault(key, set()).add((src, dst))

    for key, directions in links_by_pair.items():
        if len(directions) != 2:
            raise ValueError(f"topology link {key} is not represented in both directions")

    prefix_by_endpoint = {
        endpoint: _prefix_for_edge(index)
        for index, endpoint in enumerate(endpoints)
    }
    return devices, endpoints, links_by_pair, prefix_by_endpoint


def _write_topology(path: Path, links_by_pair):
    rows = []
    for left, right in sorted(links_by_pair):
        # Tulkun's four-column topology syntax gives each end its local port.
        # The DSRVM generator names each local port after the peer device.
        rows.append(f"{left} {right} {right} {left}")
    _write(path, rows)


def _write_rules(config_dir: Path, devices, initial_rules, prefix_by_endpoint):
    by_device = {device: [] for device in devices}
    seen = set()
    for rule in initial_rules:
        device = rule["device"]
        prefix = str(ip_network(rule["prefix"], strict=False))
        out = rule.get("out")
        key = (device, prefix)
        if device not in by_device:
            raise ValueError(f"rule references unknown device {device}")
        if key in seen:
            raise ValueError(f"Tulkun adapter requires unique device/prefix rules: {key}")
        seen.add(key)
        if out is None:
            # An explicit drop rule is equivalent to the implicit drop default
            # for this generated workload's disjoint destination prefixes.
            continue
        if out not in devices or out == device:
            raise ValueError(f"invalid next hop {out!r} for {device}")
        network = ip_network(prefix, strict=False)
        by_device[device].append(
            f"ALL {int(network.network_address)} {network.prefixlen} {out}"
        )

    for directory in ("rule", "rule_incremental"):
        for device in devices:
            rows = sorted(by_device[device], key=lambda row: tuple(
                int(value) for value in row.split()[1:3]
            ))
            _write(config_dir / directory / device, rows)

    # Each destination label indexes exactly the destination subnet it denotes.
    _write(config_dir / "packet_space", (
        f"{endpoint} {int(ip_network(prefix).network_address)} "
        f"{ip_network(prefix).prefixlen}"
        for endpoint, prefix in prefix_by_endpoint.items()
    ))


def _write_updates(config_dir: Path, sequential_workload, devices):
    active = {int(rule["id"]): dict(rule) for rule in sequential_workload["rules"]}
    rows = []
    for batch in sequential_workload["event_batches"]:
        if len(batch.get("updates", [])) != 1:
            raise ValueError("Tulkun sequential adapter requires exactly one update per event")
        update = batch["updates"][0]
        op = update["op"]
        if op == "remove":
            rule_id = int(update["id"])
            old = active.pop(rule_id, None)
            if old is None:
                raise ValueError(f"remove references inactive rule id {rule_id}")
            if old.get("out") is None:
                raise ValueError("sequential trace must not remove an explicit drop rule")
            device = old["device"]
            network = ip_network(old["prefix"], strict=False)
            rows.append(
                f"{device} delete {int(network.network_address)} "
                f"{network.prefixlen} {old['out']}"
            )
        elif op == "add":
            rule = dict(update["rule"])
            rule_id = int(rule["id"])
            if rule_id in active:
                raise ValueError(f"add references active rule id {rule_id}")
            if rule.get("out") is None:
                raise ValueError("Tulkun adapter represents drop by deleting the forwarding rule")
            if rule["device"] not in devices or rule["out"] not in devices:
                raise ValueError(f"invalid add rule: {rule}")
            network = ip_network(rule["prefix"], strict=False)
            rows.append(
                f"{rule['device']} insert {int(network.network_address)} "
                f"{network.prefixlen} {rule['out']}"
            )
            active[rule_id] = rule
        else:
            raise ValueError(
                f"unsupported sequential operation {op!r}; expected add/remove only"
            )

    if len(rows) != len(sequential_workload["event_batches"]):
        raise AssertionError("Tulkun update sequence does not have one row per DSRVM event")
    _write(config_dir / "rule_incremental" / "incremental_sequence", rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", type=Path)
    parser.add_argument("--tulkun-repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True,
                        help="destination config directory, e.g. .../tulkun/config/ft_k4_s1")
    args = parser.parse_args()

    try:
        if sys.version_info < (3, 9):
            raise RuntimeError(
                "Tulkun export requires the Tulkun Python 3.9+ environment; "
                "run this script with vendor/tulkun/.venv/bin/python"
            )
        workload_bytes = args.workload.read_bytes()
        data = json.loads(workload_bytes)
        devices, endpoints, link_pairs, prefix_by_endpoint = _validate_and_index(data)
        config_dir = args.output.resolve()
        if config_dir.exists():
            raise FileExistsError(f"refusing to overwrite existing Tulkun config: {config_dir}")
        config_dir.mkdir(parents=True)
        _write_topology(config_dir / "topology", link_pairs)
        _write_rules(config_dir, devices, data["rules"], prefix_by_endpoint)
        _write_updates(config_dir, data, devices)

        # Import the exact pinned Tulkun planner from its own checkout. Run this
        # script with vendor/tulkun/.venv/bin/python to use its pinned deps.
        scripts_path = args.tulkun_repo.resolve() / "scripts"
        if not scripts_path.is_dir():
            raise FileNotFoundError(f"Tulkun scripts directory not found: {scripts_path}")
        sys.path.insert(0, str(scripts_path))
        from Planner.planner import Planner  # pylint: disable=import-outside-toplevel

        planner = Planner()
        planner.read_topology_from_file(str(config_dir / "topology"))
        adjacency = {device: set() for device in devices}
        for left, right in link_pairs:
            adjacency[left].add(right)
            adjacency[right].add(left)

        def shortest_distance(source, destination):
            queue = [(source, 0)]
            visited = {source}
            while queue:
                current, distance = queue.pop(0)
                if current == destination:
                    return distance
                for neighbor in adjacency[current]:
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append((neighbor, distance + 1))
            raise RuntimeError(f"no topology path between {source} and {destination}")

        pair_rows = []
        max_simple_path = len(devices) - 1
        for source in endpoints:
            for destination in endpoints:
                if source == destination:
                    continue
                distance = shortest_distance(source, destination)
                length_slack = max_simple_path - distance
                behavior = (
                    f"(exist >= 1, (`{source}`.*`{destination}` , "
                    f"(<= shortest+{length_slack})))"
                )
                states = planner.gen(None, destination, [source], behavior)
                if not states:
                    raise RuntimeError(
                        f"Tulkun planner generated no state for {source}->{destination}"
                    )
                pair_rows.append((
                    destination, [source], "exists >= 1",
                    f"{source}.*{destination}", states
                ))
        planner.output_puml(pair_rows, str(config_dir / "DPVNet.puml"), True)

        metadata = {
            "tool": "Tulkun",
            "tool_commit": "e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326",
            "source_workload_sha256": hashlib.sha256(workload_bytes).hexdigest(),
            "devices": len(devices),
            "endpoint_count": len(endpoints),
            "reachability_invariants": len(pair_rows),
            "sequential_events": len(data["event_batches"]),
            "path_length_bound": f"at most {max_simple_path} hops (simple paths only)",
            "property_scope": "ordered edge-switch source/destination pairs, destination-edge subnet",
        }
        (config_dir / "dsrvm_export_metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )
        print(json.dumps(metadata, indent=2))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, ImportError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
