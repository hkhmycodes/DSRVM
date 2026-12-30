#!/usr/bin/env python3
"""Deterministic exporters for the DSRVM RQ2 external-baseline protocol."""

from __future__ import annotations

import copy
import json
import ipaddress
from pathlib import Path
from typing import Any


def sequentialize_workload(workload: dict[str, Any]) -> dict[str, Any]:
    """Expand atomic batches to one primitive rule operation per snapshot.

    A DSRVM replace is represented as remove(old rule), then add(new rule).
    This gives APKeep and Tulkun the same visible sequence of rule operations.
    """
    result = copy.deepcopy(workload)
    active = {int(rule["id"]): copy.deepcopy(rule) for rule in result["rules"]}
    sequential_batches = []
    ordinal = 0

    def append_event(source_batch: dict[str, Any], update: dict[str, Any], suffix: str) -> None:
        nonlocal ordinal
        ordinal += 1
        sequential_batches.append({
            "id": f"{source_batch['id']}-{ordinal:05d}-{suffix}",
            "kind": f"sequential-{source_batch.get('kind', 'update')}",
            "source_batch_id": source_batch["id"],
            "updates": [update],
        })

    for source_batch in workload["event_batches"]:
        for update in source_batch["updates"]:
            operation = update["op"]
            if operation == "replace":
                new_rule = copy.deepcopy(update["rule"])
                rule_id = int(new_rule["id"])
                old_rule = active.pop(rule_id, None)
                if old_rule is None:
                    raise ValueError(f"cannot sequentialize replace of unknown rule id {rule_id}")
                append_event(
                    source_batch, {"op": "remove", "id": rule_id}, "withdraw"
                )
                append_event(
                    source_batch, {"op": "add", "rule": new_rule}, "install"
                )
                active[rule_id] = new_rule
            elif operation == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"cannot sequentialize duplicate add of rule id {rule_id}")
                append_event(source_batch, {"op": "add", "rule": rule}, "install")
                active[rule_id] = rule
            elif operation == "remove":
                rule_id = int(update["id"])
                if rule_id not in active:
                    raise ValueError(f"cannot sequentialize removal of unknown rule id {rule_id}")
                append_event(source_batch, {"op": "remove", "id": rule_id}, "withdraw")
                del active[rule_id]
            else:
                raise ValueError(f"unsupported update operation: {operation}")

    result["event_batches"] = sequential_batches
    result["updates"] = [
        copy.deepcopy(update)
        for batch in sequential_batches
        for update in batch["updates"]
    ]
    result.setdefault("metadata", {})
    result["metadata"]["update_protocol"] = "sequential-single-rule"
    result["metadata"]["sequentialized_from_atomic_batches"] = True
    result["metadata"]["replacement_policy"] = "replace = remove(old) followed by add(new)"
    result["metadata"]["sequential_event_count"] = len(sequential_batches)
    return result


def _write_lines(path: Path, lines) -> None:
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def export_apkeep(workload: dict[str, Any], directory: Path, name: str) -> int:
    """Write APKeep's native topology, initial FIB, and one file per event."""
    from benchmark import prepare

    names, ports, links, initial, updates = prepare(workload)
    flat_ports = [port for group in ports for port in group]
    encoded_ports = dict(enumerate(flat_ports, start=1))
    reserved = {"self", "__exp2_drop"}
    if any(not token or any(char.isspace() for char in token)
           for token in [*names, *encoded_ports.values()]):
        raise ValueError("APKeep device and port names must be single tokens")
    if reserved.intersection(encoded_ports.values()):
        raise ValueError("APKeep export reserves self and __exp2_drop as port names")

    def format_rule(operation, rule):
        device, prefix, port = rule
        out = encoded_ports[port] if port else "__exp2_drop"
        return (f"{operation} fwd {names[device]} {int(prefix.network_address)} "
                f"{prefix.prefixlen} {out} {prefix.prefixlen}")

    active = initial.copy()

    def check_prefixes():
        keys = {(device, prefix) for device, prefix, _ in active.values()}
        if len(keys) != len(active):
            raise ValueError("APKeep export requires one active rule per device and prefix")

    check_prefixes()
    event_files = []
    for operation, rule_id, replacement in updates:
        lines = []
        if operation != "add":
            if rule_id not in active:
                raise ValueError(f"APKeep update removes unknown rule id {rule_id}")
            lines.append(format_rule("-", active.pop(rule_id)))
        if operation != "remove":
            if replacement is None:
                raise ValueError(f"APKeep add/replace has no replacement for rule {rule_id}")
            lines.append(format_rule("+", replacement))
            active[rule_id] = replacement
        check_prefixes()
        if len(lines) != 1:
            raise ValueError(
                "APKeep sequential protocol requires exactly one primitive change per event; "
                "use sequentialize_workload() before exporting"
            )
        event_files.append(lines)

    directory.mkdir(parents=True, exist_ok=False)
    parameters = {
        "NAME": name,
        "PRINT_RESULT_INTERVAL": 1,
        "WRITE_RESULT_INTERVAL": 1,
        "GC_INTERVAL": 1000000,
    }
    (directory / "parameters.json").write_text(
        json.dumps(parameters, indent=2) + "\n", encoding="utf-8"
    )
    _write_lines(directory / "devices.txt", names)
    _write_lines(directory / "topo.txt", (
        f"{names[src]} {encoded_ports[port]} {names[dst]} exp2-in-{port}"
        for (src, port), dst in links.items()
    ))
    _write_lines(directory / "initial", (
        format_rule("+", rule) for _, rule in sorted(initial.items())
    ))
    _write_lines(directory / "updates", (line for lines in event_files for line in lines))
    for index, lines in enumerate(event_files, 1):
        _write_lines(directory / f"event-{index:06d}", lines)
    return len(event_files)


def _ip_prefix(rule: dict[str, Any]) -> tuple[int, int]:
    network = ipaddress.ip_network(rule["prefix"], strict=True)
    if network.version != 4:
        raise ValueError("the RQ2 external-baseline adapters currently support IPv4 only")
    return int(network.network_address), network.prefixlen


def _out_port(rule: dict[str, Any]) -> str:
    return rule["out"] if rule.get("out") is not None else "drop"


def export_tulkun(workload: dict[str, Any], config_dir: Path) -> tuple[int, int]:
    """Create Tulkun's native config tree for endpoint-pair reachability."""
    devices = list(workload["devices"])
    edges = list(workload["destination_edges"])
    rules = list(workload["rules"])
    config_dir.mkdir(parents=True, exist_ok=False)
    (config_dir / "rule").mkdir()
    (config_dir / "rule_incremental").mkdir()

    # Tulkun topology entries are undirected device/port pairs. The RQ2
    # workload names each physical port by its peer device.
    undirected = set()
    for link in workload["links"]:
        a, b = link["src"], link["dst"]
        if a == b:
            continue
        key = tuple(sorted((a, b)))
        undirected.add(key)
    _write_lines(
        config_dir / "topology",
        (f"{a} {b} {b} {a}" for a, b in sorted(undirected))
    )

    # A packet-space label is the destination edge switch; it maps to that
    # edge's represented host subnet. The generated DPVNet queries use the
    # same labels for all ordered endpoint pairs.
    packet_spaces = []
    for index, edge in enumerate(edges):
        second, third = divmod(index, 256)
        prefix = ipaddress.ip_network(f"10.{second}.{third}.0/24")
        packet_spaces.append(f"{edge} {int(prefix.network_address)} {prefix.prefixlen}")
    _write_lines(config_dir / "packet_space", packet_spaces)

    rules_by_device = {device: [] for device in devices}
    for rule in rules:
        ip, prefix = _ip_prefix(rule)
        rules_by_device[rule["device"]].append(
            f"fw {ip} {prefix} {_out_port(rule)}"
        )

    for device in devices:
        content = ["fw 0 0 drop"]
        content.extend(sorted(rules_by_device[device]))
        _write_lines(config_dir / "rule" / device, content)
        _write_lines(config_dir / "rule_incremental" / device, content)

    active = {int(rule["id"]): copy.deepcopy(rule) for rule in rules}
    sequence = []
    for batch in workload["event_batches"]:
        for update in batch["updates"]:
            operation = update["op"]
            if operation == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"Tulkun sequence adds active rule id {rule_id}")
                ip, prefix = _ip_prefix(rule)
                sequence.append(
                    f"{rule['device']} insert {ip} {prefix} {_out_port(rule)}"
                )
                active[rule_id] = rule
            elif operation == "remove":
                rule_id = int(update["id"])
                old = active.pop(rule_id, None)
                if old is None:
                    raise ValueError(f"Tulkun sequence removes unknown rule id {rule_id}")
                ip, prefix = _ip_prefix(old)
                sequence.append(
                    f"{old['device']} delete {ip} {prefix} {_out_port(old)}"
                )
            else:
                raise ValueError(
                    "Tulkun sequential exporter requires a workload with replacements "
                    "expanded to remove/add operations"
                )
    _write_lines(config_dir / "rule_incremental" / "incremental_sequence", sequence)
    return len(sequence), len(edges) * (len(edges) - 1)


def export_flash(workload: dict[str, Any], output_file: Path) -> int:
    """Write a simple whitespace protocol consumed by FlashLoopAdapter.java."""
    lines = []
    devices = list(workload["devices"])
    if any(any(ch.isspace() for ch in item) for item in devices):
        raise ValueError("Flash adapter does not support whitespace in device names")
    lines.extend(f"DEVICE {device}" for device in devices)

    undirected = sorted({
        tuple(sorted((link["src"], link["dst"])))
        for link in workload["links"]
        if link["src"] != link["dst"]
    })
    for a, b in undirected:
        lines.append(f"LINK {a} {b} {b} {a}")

    for rule in workload["rules"]:
        ip, prefix = _ip_prefix(rule)
        out = rule["out"] if rule.get("out") is not None else "__drop__"
        lines.append(
            f"RULE {int(rule['id'])} {rule['device']} {ip} {prefix} {out}"
        )

    for batch in workload["event_batches"]:
        lines.append(f"BATCH {batch['id']}")
        for update in batch["updates"]:
            op = update["op"]
            if op == "remove":
                lines.append(f"REMOVE {int(update['id'])}")
            elif op in ("add", "replace"):
                rule = update["rule"]
                ip, prefix = _ip_prefix(rule)
                out = rule["out"] if rule.get("out") is not None else "__drop__"
                lines.append(
                    f"{op.upper()} {int(rule['id'])} {rule['device']} {ip} {prefix} {out}"
                )
            else:
                raise ValueError(f"unsupported Flash operation: {op}")
        lines.append("END")
    output_file.parent.mkdir(parents=True, exist_ok=True)
    _write_lines(output_file, lines)
    return len(workload["event_batches"])


def generate_tulkun_dpvnet(
    tulkun_root: Path,
    config_dir: Path,
    endpoints: list[str],
    python_executable: Path | None = None,
) -> int:
    """Call Tulkun's pinned Planner to generate only edge-to-edge queries."""
    helper = Path(__file__).with_name("make_tulkun_dpvnet.py")
    if python_executable is None:
        candidate = tulkun_root / ".venv" / "bin" / "python"
        python_executable = candidate if candidate.exists() else Path("python3")
    command = [
        str(python_executable),
        str(helper),
        "--scripts", str(tulkun_root / "scripts"),
        "--topology", str(config_dir / "topology"),
        "--output", str(config_dir / "DPVNet.puml"),
        "--endpoints-json", json.dumps(endpoints),
    ]
    completed = __import__("subprocess").run(
        command, cwd=tulkun_root, text=True, capture_output=True
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Tulkun DPVNet generation failed:\n"
            + completed.stdout + completed.stderr
        )
    return int(completed.stdout.strip().splitlines()[-1])


__all__ = [
    "sequentialize_workload",
    "export_apkeep",
    "export_tulkun",
    "export_flash",
    "generate_tulkun_dpvnet",
]
