#!/usr/bin/env python3
"""Export a single-next-hop Experiment 2 workload to APKeep's text format."""

import argparse
import json
from pathlib import Path

from benchmark import prepare


def write_lines(path, lines):
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")


def export(workload, directory):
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
            lines.append(format_rule("-", active.pop(rule_id)))
        if operation != "remove":
            lines.append(format_rule("+", replacement))
            active[rule_id] = replacement
        check_prefixes()
        event_files.append(lines)

    directory.mkdir()
    config_name = "dsrvm_" + directory.parent.name.replace("-", "_") + "_apkeep"
    (directory / "parameters.json").write_text(
        json.dumps({"NAME": config_name}, indent=2) + "\\n", encoding="utf-8"
    )
    write_lines(directory / "devices.txt", names)
    write_lines(directory / "topo.txt", (
        f"{names[src]} {encoded_ports[port]} {names[dst]} exp2-in-{port}"
        for (src, port), dst in links.items()
    ))
    write_lines(directory / "initial", (
        format_rule("+", rule) for _, rule in sorted(initial.items())
    ))
    write_lines(directory / "updates", (line for lines in event_files for line in lines))
    for index, lines in enumerate(event_files, 1):
        write_lines(directory / f"event-{index:06d}", lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workload", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    try:
        export(json.loads(args.workload.read_text()), args.output_directory)
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
