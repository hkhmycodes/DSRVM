#!/usr/bin/env python3
"""Deterministic exporters for the DSRVM RQ2 external-baseline protocol."""

from __future__ import annotations

import copy
import ipaddress
import json
from pathlib import Path
import subprocess
from typing import Any


def per_rule_workload(workload: dict[str, Any]) -> dict[str, Any]:
    """Split every source batch to one rule-level update; keep replace atomic."""
    result = copy.deepcopy(workload)
    events = []
    ordinal = 0
    for source_batch in workload["event_batches"]:
        for update in source_batch["updates"]:
            ordinal += 1
            events.append({
                "id": f"{source_batch['id']}-{ordinal:05d}",
                "kind": f"rule-level-{source_batch.get('kind', 'update')}",
                "source_batch_id": source_batch["id"],
                "updates": [copy.deepcopy(update)],
            })
    result["event_batches"] = events
    result["updates"] = [
        copy.deepcopy(update)
        for batch in events for update in batch["updates"]
    ]
    result.setdefault("metadata", {})
    result["metadata"]["update_protocol"] = "sequential-one-rule"
    result["metadata"]["sequential_event_count"] = len(events)
    result["metadata"]["replacement_policy"] = "one atomic native modify per replaced rule"
    return result


def apkeep_workload(workload: dict[str, Any]) -> dict[str, Any]:
    """Expand replacements to separate withdrawals and installs for APKeep."""
    result = copy.deepcopy(workload)
    active = {int(rule["id"]): copy.deepcopy(rule) for rule in result["rules"]}
    events = []
    ordinal = 0

    for source_batch in workload["event_batches"]:
        for update in source_batch["updates"]:
            op = update["op"]
            if op == "replace":
                replacement = copy.deepcopy(update["rule"])
                rule_id = int(replacement["id"])
                if active.pop(rule_id, None) is None:
                    raise ValueError(f"cannot APKeep-expand unknown rule id {rule_id}")
                primitives = (
                    ("withdraw", {"op": "remove", "id": rule_id}),
                    ("install", {"op": "add", "rule": replacement}),
                )
            elif op == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"cannot APKeep-expand duplicate add of rule {rule_id}")
                active[rule_id] = rule
                primitives = (("install", {"op": "add", "rule": rule}),)
            elif op == "remove":
                rule_id = int(update["id"])
                if active.pop(rule_id, None) is None:
                    raise ValueError(f"cannot APKeep-expand unknown rule id {rule_id}")
                primitives = (("withdraw", {"op": "remove", "id": rule_id}),)
            else:
                raise ValueError(f"unsupported update operation {op}")

            for suffix, primitive in primitives:
                ordinal += 1
                events.append({
                    "id": f"{source_batch['id']}-{ordinal:05d}-{suffix}",
                    "kind": f"apkeep-primitive-{source_batch.get('kind', 'update')}",
                    "source_batch_id": source_batch["id"],
                    "updates": [primitive],
                })

    result["event_batches"] = events
    result["updates"] = [
        copy.deepcopy(update)
        for batch in events for update in batch["updates"]
    ]
    result.setdefault("metadata", {})
    result["metadata"]["update_protocol"] = "sequential-apkeep-primitive"
    result["metadata"]["sequential_event_count"] = len(events)
    result["metadata"]["replacement_policy"] = "replace = separately verified remove then add"
    return result


def _write_lines(path: Path, lines) -> None:
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def export_apkeep(workload: dict[str, Any], directory: Path, name: str) -> int:
    """Write APKeep native topology, initial FIB, and one file per primitive."""
    from benchmark import prepare

    names, ports, links, initial, updates = prepare(workload)
    flat_ports = [port for group in ports for port in group]
    reserved = {"self", "__exp2_drop"}
    if any(not token or any(char.isspace() for char in token)
           for token in [*names, *flat_ports]):
        raise ValueError("APKeep device and port names must be single tokens")
    if reserved.intersection(flat_ports):
        raise ValueError("APKeep export reserves self and __exp2_drop as port names")

    # APKeep positions are device/port pairs, so an identifier must be unique
    # per local port rather than merely per port-name string.
    port_ids = {}
    next_port_id = 1
    for device_index, group in enumerate(ports):
        for port in group:
            key = (device_index, port)
            if key in port_ids:
                raise ValueError(f"duplicate APKeep local port {key}")
            port_ids[key] = next_port_id
            next_port_id += 1

    def format_rule(operation, rule):
        device, prefix, port = rule
        if port:
            try:
                out = port_ids[(device, port)]
            except KeyError as exc:
                raise ValueError(
                    f"APKeep rule references unknown local port {names[device]}:{port}"
                ) from exc
        else:
            out = "__exp2_drop"
        return (f"{operation} fwd {names[device]} {int(prefix.network_address)} "
                f"{prefix.prefixlen} {out} {prefix.prefixlen}")

    active = initial.copy()
    event_files = []
    for operation, rule_id, replacement in updates:
        lines = []
        if operation != "add":
            if rule_id not in active:
                raise ValueError(f"APKeep update removes unknown rule id {rule_id}")
            lines.append(format_rule("-", active.pop(rule_id)))
        if operation != "remove":
            if replacement is None:
                raise ValueError(f"APKeep update has no replacement for rule {rule_id}")
            lines.append(format_rule("+", replacement))
            active[rule_id] = replacement
        if len(lines) != 1:
            raise ValueError(
                "APKeep needs one primitive change per event; apply apkeep_workload() first"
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
        f"{names[src]} {port_ids[(src, port)]} {names[dst]} exp2-in-{src}-{port_ids[(src, port)]}"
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
    """Create Tulkun's endpoint-pair config and native one-rule update trace."""
    devices = list(workload["devices"])
    edges = list(workload["destination_edges"])
    rules = list(workload["rules"])
    config_dir.mkdir(parents=True, exist_ok=False)
    (config_dir / "rule").mkdir()
    (config_dir / "rule_incremental").mkdir()

    undirected = {
        tuple(sorted((link["src"], link["dst"])))
        for link in workload["links"]
        if link["src"] != link["dst"]
    }
    _write_lines(config_dir / "topology", (
        f"{a} {b} {b} {a}" for a, b in sorted(undirected)
    ))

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
        if len(batch["updates"]) != 1:
            raise ValueError("Tulkun exporter expects one rule operation per event batch")
        update = batch["updates"][0]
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
        elif operation == "replace":
            new = copy.deepcopy(update["rule"])
            rule_id = int(new["id"])
            old = active.get(rule_id)
            if old is None:
                raise ValueError(f"Tulkun sequence modifies unknown rule id {rule_id}")
            if old["device"] != new["device"] or old["prefix"] != new["prefix"]:
                raise ValueError("Tulkun modify only supports changing a rule action")
            ip, prefix = _ip_prefix(old)
            sequence.append(
                f"{old['device']} modify {ip} {prefix} {_out_port(old)} {_out_port(new)}"
            )
            active[rule_id] = new
        else:
            raise ValueError(f"unsupported Tulkun operation: {operation}")

    _write_lines(config_dir / "rule_incremental" / "incremental_sequence", sequence)
    return len(sequence), len(edges) * (len(edges) - 1)


def export_flash(workload: dict[str, Any], output_file: Path) -> int:
    """Write the workload protocol consumed by FlashLoopAdapter.java."""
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
        lines.append(f"LINK {a} {a}>{b} {b} {b}>{a}")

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
    completed = subprocess.run(
        command, cwd=tulkun_root, text=True, capture_output=True
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "Tulkun DPVNet generation failed:\n"
            + completed.stdout + completed.stderr
        )
    try:
        return int(completed.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError) as exc:
        raise RuntimeError(
            "Tulkun planner did not emit a query count:\n"
            + completed.stdout + completed.stderr
        ) from exc


__all__ = [
    "per_rule_workload",
    "apkeep_workload",
    "export_apkeep",
    "export_tulkun",
    "export_flash",
    "generate_tulkun_dpvnet",
]
