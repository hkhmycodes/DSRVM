#!/usr/bin/env python3
"""Expand atomic workload batches into sequential single-rule state transitions.

A route replacement is normalized to:
  remove old forwarding action (if old action is not DROP)
  add new forwarding action (if new action is not DROP)

DROP is represented by absence of a forwarding rule, matching the generated
single-next-hop workload's implicit table-miss behavior. This normalization
avoids tool-specific synthetic DROP ports and gives APKeep/Tulkun/DSRVM the same
intermediate snapshots. Every emitted event contains exactly one primitive
operation. The source atomic workload is retained in metadata for provenance.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from pathlib import Path


def sequentialize(workload):
    result = copy.deepcopy(workload)
    active = {int(rule["id"]): copy.deepcopy(rule) for rule in workload["rules"]}
    events = []
    event_counter = 0

    def emit(update, source_batch, source_kind, suffix):
        nonlocal event_counter
        event_counter += 1
        event_id = f"seq-{event_counter:05d}-{source_batch}-{suffix}"
        events.append({
            "id": event_id,
            "kind": f"{source_kind}:{suffix}",
            "source_batch_id": source_batch,
            "updates": [copy.deepcopy(update)],
        })

    for batch_index, batch in enumerate(workload["event_batches"], 1):
        source_id = batch.get("id", f"batch-{batch_index}")
        source_kind = batch.get("kind", "update")
        for update_index, update in enumerate(batch["updates"], 1):
            op = update["op"]
            if op == "remove":
                rule_id = int(update["id"])
                old = active.pop(rule_id, None)
                if old is None:
                    raise ValueError(f"{source_id}: remove of inactive rule {rule_id}")
                if old.get("out") is not None:
                    emit({"op": "remove", "id": rule_id},
                         source_id, source_kind, f"u{update_index}-remove")
            elif op == "add":
                rule = copy.deepcopy(update["rule"])
                rule_id = int(rule["id"])
                if rule_id in active:
                    raise ValueError(f"{source_id}: add of active rule {rule_id}")
                active[rule_id] = rule
                if rule.get("out") is not None:
                    emit({"op": "add", "rule": rule},
                         source_id, source_kind, f"u{update_index}-add")
            elif op == "replace":
                new_rule = copy.deepcopy(update["rule"])
                rule_id = int(new_rule["id"])
                old_rule = active.get(rule_id)
                if old_rule is None:
                    raise ValueError(f"{source_id}: replace of inactive rule {rule_id}")
                if old_rule.get("device") != new_rule.get("device") or \
                   old_rule.get("prefix") != new_rule.get("prefix"):
                    raise ValueError(
                        f"{source_id}: replace must preserve device and prefix (rule {rule_id})"
                    )
                del active[rule_id]
                if old_rule.get("out") is not None:
                    emit({"op": "remove", "id": rule_id},
                         source_id, source_kind, f"u{update_index}-replace-remove")
                active[rule_id] = new_rule
                if new_rule.get("out") is not None:
                    emit({"op": "add", "rule": new_rule},
                         source_id, source_kind, f"u{update_index}-replace-add")
            else:
                raise ValueError(f"{source_id}: unsupported operation {op!r}")

    result["event_batches"] = events
    result["updates"] = [copy.deepcopy(event["updates"][0]) for event in events]
    result["metadata"] = dict(result.get("metadata", {}))
    result["metadata"].update({
        "update_semantics": "sequential-single-rule",
        "source_event_batch_count": len(workload["event_batches"]),
        "sequential_primitive_event_count": len(events),
        "replacement_policy": "route replacement expands to remove then add; DROP is implicit absence",
        "source_workload_sha256": hashlib.sha256(
            json.dumps(workload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
    })
    if any(len(event["updates"]) != 1 for event in result["event_batches"]):
        raise AssertionError("internal error: sequential events are not single-update")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="atomic workload JSON")
    parser.add_argument("output", type=Path, help="sequential workload JSON")
    parser.add_argument("--force", action="store_true", help="overwrite output if it exists")
    args = parser.parse_args()
    if args.output.exists() and not args.force:
        parser.error(f"output already exists: {args.output}; pass --force to overwrite")
    try:
        workload = json.loads(args.input.read_text(encoding="utf-8"))
        result = sequentialize(workload)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))
    print(f"Sequential events: {len(result['event_batches'])}")
    print(f"Source workload SHA-256: {result['metadata']['source_workload_sha256']}")
    print(f"Output: {args.output}")


if __name__ == "__main__":
    main()
