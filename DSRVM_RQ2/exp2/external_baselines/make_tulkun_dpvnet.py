#!/usr/bin/env python3
"""Generate a Tulkun DPVNet containing only selected ordered endpoint pairs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scripts", type=Path, required=True)
    parser.add_argument("--topology", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--endpoints-json", required=True)
    args = parser.parse_args()

    sys.path.insert(0, str(args.scripts.resolve()))
    from Planner.planner import Planner

    endpoints = json.loads(args.endpoints_json)
    if not isinstance(endpoints, list) or len(endpoints) < 2:
        raise ValueError("at least two endpoint device names are required")
    if len(set(endpoints)) != len(endpoints):
        raise ValueError("endpoint device names must be unique")

    planner = Planner()
    planner.read_topology_from_file(str(args.topology))
    missing = sorted(set(endpoints) - planner.devices)
    if missing:
        raise ValueError(f"endpoints missing from Tulkun topology: {missing}")

    states_pair = []
    tick = chr(96)
    for source in endpoints:
        for destination in endpoints:
            if source == destination:
                continue
            behavior = (
                f"(exist >= 1, ({tick}{source}{tick}.*{tick}{destination}{tick} , "
                "(<= shortest+2)))"
            )
            states = planner.gen(None, destination, [source], behavior)
            if states:
                states_pair.append((
                    destination,
                    [source],
                    "exists >= 1",
                    f"{source}.*{destination}",
                    states,
                ))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    planner.output_puml(states_pair, str(args.output), True)
    print(len(states_pair))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
