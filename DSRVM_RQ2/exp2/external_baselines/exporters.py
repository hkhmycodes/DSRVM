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
    """Build Tulkun's sequential trace using implicit DROP and add/remove.

    The pinned Tulkun modifyRule implementation does not re-register a
    replacement in its device rule lookup list. A later modification of the
    same rule is rejected. The text interface also cannot encode a per-prefix
    DROP action as a next-hop port. With the workload's exact /24 routes and
    implicit /0 DROP default, route-to-DROP is therefore a delete, DROP-to-
    route is an insert, and route-to-route is delete then insert. DSRVM is run
    on this identical derived sequence.
    """
    result = copy.deepcopy(workload)
    active = {int(rule["id"]): copy.deepcopy(rule) for rule in result["rules"]}
    events = []
    ordinal = 0

    def append_event(source_batch, suffix, update):
        nonlocal ordinal
        ordinal += 1
        events.append({
            "id": f"{source_batch['id']}-{ordinal:05d}-{suffix}",
            "kind": f"tulkun-primitive-{source_batch.get('kind', 'update')}-{suffix}",
            "source_batch_id": source_batch["id"],
            "updates": [copy.deepcopy(update)],
        })

    for source_batch in workload["event_batches"]:
        for update in source_batch["updates"]:
            operation = update["op"]
            if operation == "replace":
                new_rule = copy.deepcopy(update["rule"])
                rule_id = int(new_rule["id"])
                old_rule = active.get(rule_id)

                if new_rule.get("out") is None:
                    if old_rule is None:
                        raise ValueError(
                            f"Tulkun blackhole transition targets inactive rule {rule_id}"
                        )
                    append_event(source_batch, "delete", {"op": "remove", "id": rule_id})
                    active.pop(rule_id)

                elif old_rule is None:
                    append_event(source_batch, "insert", {"op": "add", "rule": new_rule})
                    active[rule_id] = new_rule

                else:
                    append_event(source_batch, "delete", {"op": "remove", "id": rule_id})
                    append_event(source_batch, "insert", {"op": "add", "rule": new_rule})
                    active[rule_id] = new_rule

            elif operation == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"Tulkun primitive trace cannot add active rule {rule_id}")
                if rule.get("out") is None:
                    raise ValueError(
                        f"Standalone DROP add for rule {rule_id} is not representable; "
                        "use absence under the implicit DROP default"
                    )
                append_event(source_batch, "insert", {"op": "add", "rule": rule})
                active[rule_id] = rule

            elif operation == "remove":
                rule_id = int(update["id"])
                if active.pop(rule_id, None) is None:
                    raise ValueError(f"Tulkun primitive trace cannot remove inactive rule {rule_id}")
                append_event(source_batch, "delete", {"op": "remove", "id": rule_id})

            else:
                raise ValueError(f"unsupported update operation {operation}")

    result["event_batches"] = events
    result["updates"] = [
        copy.deepcopy(update)
        for batch in events for update in batch["updates"]
    ]
    result.setdefault("metadata", {})
    result["metadata"]["update_protocol"] = "sequential-tulkun-delete-insert"
    result["metadata"]["sequential_event_count"] = len(events)
    result["metadata"]["replacement_policy"] = (
        "route-to-route = delete then insert; route-to-DROP = delete and use implicit DROP; "
        "DROP-to-route = insert; DSRVM uses the identical trace"
    )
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
                # APKeep represents replacement as two primitive events, but
                # the logical active state after the pair is the new rule.
                # Keep that state so later replacements of the same ID work.
                active[rule_id] = replacement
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
    from benchmark import DROP, prepare

    names, ports, links, initial, updates = prepare(workload)
    flat_ports = [port for group in ports for port in group]
    reserved = {"self", "__exp2_drop"}
    if any(not token or any(char.isspace() for char in token)
           for token in [*names, *flat_ports]):
        raise ValueError("APKeep device and port names must be single tokens")
    if reserved.intersection(flat_ports):
        raise ValueError("APKeep export reserves self and __exp2_drop as port names")

    # benchmark.prepare() already returns APKeep's unique integer local-port
    # identifiers in each rule tuple and in the directed-link keys.
    def format_rule(operation, rule):
        device, prefix, port = rule
        out = "__exp2_drop" if port == DROP else port
        return (f"{operation} fwd {names[device]} {int(prefix.network_address)} "
                f"{prefix.prefixlen} {out} {prefix.prefixlen}")

    # APKeep's public interface has one primitive update per input file.
    # Reconstruct each event from the prepared updates while maintaining the
    # active rule table so withdrawals use the old rule's exact match/action.
    if (len(workload["event_batches"]) != len(updates)
            or any(len(batch["updates"]) != 1 for batch in workload["event_batches"])):
        raise ValueError("APKeep export expects one primitive update per event batch")

    event_files = []
    active_rules = initial.copy()
    for operation, rule_id, replacement in updates:
        if operation == "remove":
            old_rule = active_rules.pop(rule_id, None)
            if old_rule is None:
                raise ValueError(f"APKeep export cannot remove inactive rule {rule_id}")
            event_lines = [format_rule("-", old_rule)]
        elif operation == "add":
            if rule_id in active_rules:
                raise ValueError(f"APKeep export cannot add active rule {rule_id}")
            if replacement is None:
                raise ValueError(f"APKeep export missing installed rule {rule_id}")
            active_rules[rule_id] = replacement
            event_lines = [format_rule("+", replacement)]
        else:
            raise ValueError(
                f"APKeep export requires primitive add/remove updates, got {operation}"
            )
        event_files.append(event_lines)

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
    # Map each directed device pair to the local port at its source.
    # For src->dst, APKeep needs the port at dst that leads back to src.
    # Do not reuse the forward port: DSRVM assigns globally unique port IDs,
    # so the two ends of one physical link intentionally have different IDs.
    port_by_pair = {}
    for (src, local_port), dst in links.items():
        pair = (src, dst)
        if pair in port_by_pair:
            raise ValueError(
                f"APKeep topology has multiple links between {names[src]} and {names[dst]}"
            )
        port_by_pair[pair] = local_port

    topology_lines = []
    for (src, port), dst in sorted(links.items()):
        peer_port = port_by_pair.get((dst, src))
        if peer_port is None:
            raise ValueError(
                f"APKeep link {names[src]}:{port}->{names[dst]} has no reverse local port"
            )
        topology_lines.append(
            f"{names[src]} {port} {names[dst]} {peer_port}"
        )
    _write_lines(directory / "topo.txt", topology_lines)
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
    out = rule.get("out")
    if out is None:
        raise ValueError(
            "Tulkun's rule-file and incremental text interfaces do not encode "
            "an explicit DROP action as a next-hop port. Represent DROP by "
            "removing the specific rule and relying on Tulkun's implicit DROP default."
        )
    return out


def per_rule_workload(workload: dict[str, Any]) -> dict[str, Any]:
    """Build a Tulkun-compatible sequential trace from the original workload.

    Native modify is avoided because the pinned Tulkun implementation does
    not re-register replaced rules in its device lookup list. An explicit
    blackhole (out=None) is represented by deleting the specific /24 rule:
    Tulkun then uses its implicit DROP default. Restoring a rule from that
    absent state is one insert. Route-to-route replacements remain delete
    followed by insert. DSRVM is run on this identical derived event stream.
    """
    result = copy.deepcopy(workload)
    active = {int(rule["id"]): copy.deepcopy(rule) for rule in result["rules"]}
    events = []
    ordinal = 0

    def append_event(source_batch, suffix, update):
        nonlocal ordinal
        ordinal += 1
        events.append({
            "id": f"{source_batch['id']}-{ordinal:05d}-{suffix}",
            "kind": f"tulkun-primitive-{source_batch.get('kind', 'update')}-{suffix}",
            "source_batch_id": source_batch["id"],
            "updates": [copy.deepcopy(update)],
        })

    for source_batch in workload["event_batches"]:
        for update in source_batch["updates"]:
            operation = update["op"]
            if operation == "replace":
                new_rule = copy.deepcopy(update["rule"])
                rule_id = int(new_rule["id"])
                old_rule = active.get(rule_id)

                if new_rule.get("out") is None:
                    if old_rule is None:
                        raise ValueError(
                            f"Tulkun blackhole transition targets inactive rule {rule_id}"
                        )
                    # The absence of the specific route invokes the implicit
                    # default DROP; do not install a fake port named "drop".
                    append_event(source_batch, "delete", {"op": "remove", "id": rule_id})
                    active.pop(rule_id)

                elif old_rule is None:
                    # Restore a route after an explicit blackhole deletion.
                    append_event(source_batch, "insert", {"op": "add", "rule": new_rule})
                    active[rule_id] = new_rule

                else:
                    # A real route-to-route replacement needs two primitives.
                    append_event(source_batch, "delete", {"op": "remove", "id": rule_id})
                    append_event(source_batch, "insert", {"op": "add", "rule": new_rule})
                    active[rule_id] = new_rule

            elif operation == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"Tulkun primitive trace cannot add active rule {rule_id}")
                if rule.get("out") is None:
                    raise ValueError(
                        f"Standalone DROP add for rule {rule_id} is not representable; "
                        "use absence under the implicit DROP default"
                    )
                append_event(source_batch, "insert", {"op": "add", "rule": rule})
                active[rule_id] = rule

            elif operation == "remove":
                rule_id = int(update["id"])
                if active.pop(rule_id, None) is None:
                    raise ValueError(f"Tulkun primitive trace cannot remove inactive rule {rule_id}")
                append_event(source_batch, "delete", {"op": "remove", "id": rule_id})

            else:
                raise ValueError(f"unsupported update operation {operation}")

    result["event_batches"] = events
    result["updates"] = [
        copy.deepcopy(update)
        for batch in events for update in batch["updates"]
    ]
    result.setdefault("metadata", {})
    result["metadata"]["update_protocol"] = "sequential-tulkun-delete-insert"
    result["metadata"]["sequential_event_count"] = len(events)
    result["metadata"]["replacement_policy"] = (
        "route-to-route = delete then insert; route-to-DROP = delete and use implicit DROP; "
        "DROP-to-route = insert; DSRVM uses the identical trace"
    )
    return result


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
        # Do not serialize "fw 0 0 drop": upstream parses that as ALL[drop],
        # a fake output port. Omitting the default lets Device.readRules()
        # synthesize ForwardAction.getNullAction() (the actual DROP action).
        content = sorted(rules_by_device[device])
        _write_lines(config_dir / "rule" / device, content)
        _write_lines(config_dir / "rule_incremental" / device, content)

    active = {int(rule["id"]): copy.deepcopy(rule) for rule in rules}
    sequence = []
    for batch in workload["event_batches"]:
        if len(batch["updates"]) != 1:
            raise ValueError("Tulkun exporter expects one primitive update per event batch")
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

        else:
            raise ValueError(
                f"Tulkun sequence requires primitive add/remove operations, got {operation}"
            )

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
