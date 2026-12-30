#!/usr/bin/env python3
"""Fast unit tests for the deterministic external-baseline workload adapters."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

EXP2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP2))

from fat_tree import workload
from external_baselines.exporters import (
    apkeep_workload,
    export_apkeep,
    export_flash,
    export_tulkun,
    per_rule_workload,
)


class ExternalBaselineExporterTests(unittest.TestCase):
    def setUp(self):
        self.workload = workload(4, 7, 4)

    def test_tulkun_workload_uses_implicit_drop_and_route_primitives(self):
        result = per_rule_workload(self.workload)
        original_updates = [
            update for batch in self.workload["event_batches"] for update in batch["updates"]
        ]
        self.assertEqual(len(original_updates), 22)
        self.assertEqual(len(result["event_batches"]), 26)
        self.assertTrue(all(len(batch["updates"]) == 1 for batch in result["event_batches"]))
        self.assertFalse(any(update["op"] == "replace" for update in result["updates"]))
        self.assertTrue(all(update["op"] in {"add", "remove"} for update in result["updates"]))

        # A transition to out=None is only a delete; the implicit default is
        # DROP. Restoring from absence is only an insert.
        for batch in result["event_batches"]:
            update = batch["updates"][0]
            if batch["source_batch_id"] in {"impact-drop", "unrelated-update"}:
                self.assertEqual(update["op"], "remove")
            if batch["source_batch_id"] in {"impact-restore", "unrelated-restore"}:
                self.assertEqual(update["op"], "add")

        loop_insert = [b for b in result["event_batches"]
                       if b["source_batch_id"] == "loop-insert"]
        self.assertEqual([b["updates"][0]["op"] for b in loop_insert], [
            "remove", "add", "remove", "add", "add"
        ])

    def test_apkeep_workload_expands_each_replace_to_two_primitives(self):
        result = apkeep_workload(self.workload)
        original_updates = [
            update for batch in self.workload["event_batches"] for update in batch["updates"]
        ]
        replacements = sum(update["op"] == "replace" for update in original_updates)
        expected = len(original_updates) + replacements
        self.assertEqual(len(result["event_batches"]), expected)
        self.assertTrue(all(len(batch["updates"]) == 1 for batch in result["event_batches"]))
        self.assertFalse(any(update["op"] == "replace" for update in result["updates"]))

    def test_all_exporters_create_native_input(self):
        per_rule = per_rule_workload(self.workload)
        ap_wl = apkeep_workload(self.workload)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            ap_dir = root / "apkeep"
            ap_count = export_apkeep(ap_wl, ap_dir, "unittest-rq2")
            self.assertEqual(ap_count, len(ap_wl["event_batches"]))
            self.assertTrue((ap_dir / "topo.txt").is_file())
            self.assertTrue((ap_dir / "initial").is_file())
            self.assertEqual(len(list(ap_dir.glob("event-*"))), ap_count)

            # Every APKeep local output port must be attached to a topology link,
            # and each directed link must have the matching reverse endpoint.
            topology = {}
            for line in (ap_dir / "topo.txt").read_text(encoding="utf-8").splitlines():
                device, port, peer, peer_port = line.split()
                topology[(device, port)] = (peer, peer_port)
            for (device, port), (peer, peer_port) in topology.items():
                self.assertEqual(topology.get((peer, peer_port)), (device, port))
            connected = set(topology)
            rule_files = [ap_dir / "initial", *sorted(ap_dir.glob("event-*"))]
            for rule_file in rule_files:
                for line in rule_file.read_text(encoding="utf-8").splitlines():
                    tokens = line.split()
                    device, output_port = tokens[2], tokens[5]
                    self.assertTrue(
                        output_port == "__exp2_drop" or (device, output_port) in connected,
                        f"APKeep rule references an unattached port: {line}",
                    )

            tulkun_dir = root / "tulkun-config"
            sequence_count, pair_count = export_tulkun(per_rule, tulkun_dir)
            self.assertEqual(sequence_count, len(per_rule["event_batches"]))
            self.assertEqual(
                pair_count,
                len(self.workload["destination_edges"])
                * (len(self.workload["destination_edges"]) - 1),
            )
            self.assertTrue((tulkun_dir / "rule_incremental" / "incremental_sequence").is_file())
            self.assertEqual(
                len((tulkun_dir / "rule_incremental" / "incremental_sequence")
                    .read_text(encoding="utf-8").splitlines()),
                sequence_count,
            )

            flash_file = root / "flash.txt"
            flash_count = export_flash(self.workload, flash_file)
            self.assertEqual(flash_count, len(self.workload["event_batches"]))
            flash_text = flash_file.read_text(encoding="utf-8")
            self.assertIn("BATCH loop-insert", flash_text)
            self.assertIn("END", flash_text)

    def test_loop_updates_avoid_transient_same_link_uturns(self):
        insert_batch = next(
            batch for batch in self.workload["event_batches"]
            if batch["id"] == "loop-insert"
        )
        self.assertEqual(
            [
                (update["op"], update.get("rule", {}).get("device"),
                 update.get("rule", {}).get("out"))
                for update in insert_batch["updates"]
            ],
            [
                ("replace", "edge-0-1", "agg-0-1"),
                ("replace", "agg-0-0", "edge-0-1"),
                ("add", "edge-0-0", "agg-0-0"),
            ],
        )

        remove_batch = next(
            batch for batch in self.workload["event_batches"]
            if batch["id"] == "loop-remove"
        )
        self.assertEqual(remove_batch["updates"][0], {"op": "remove", "id": 153})
        self.assertEqual(
            [
                (update["op"], update.get("rule", {}).get("device"),
                 update.get("rule", {}).get("out"))
                for update in remove_batch["updates"][1:]
            ],
            [
                ("replace", "agg-0-0", "edge-0-0"),
                ("replace", "edge-0-1", "agg-0-0"),
            ],
        )

    def test_tulkun_export_uses_implicit_default_drop(self):
        per_rule = per_rule_workload(self.workload)
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "tulkun"
            sequence_count, pair_count = export_tulkun(per_rule, config)
            sequence = (config / "rule_incremental" / "incremental_sequence").read_text(
                encoding="utf-8"
            ).splitlines()
            self.assertEqual(sequence_count, 26)
            self.assertEqual(len(sequence), sequence_count)
            self.assertEqual(pair_count, 56)
            self.assertFalse(any(" modify " in line for line in sequence))
            self.assertFalse(any(" drop" in line for line in sequence))
            self.assertTrue(any(" delete " in line for line in sequence))
            self.assertTrue(any(" insert " in line for line in sequence))

            for rule_file in (config / "rule").iterdir():
                content = rule_file.read_text(encoding="utf-8")
                self.assertNotIn("fw 0 0 drop", content)
                self.assertNotIn(" drop", content)

            final_rule_dir = config / "rule_final"
            self.assertTrue(final_rule_dir.is_dir())
            final_files = sorted(final_rule_dir.iterdir())
            self.assertEqual(
                {item.name for item in final_files},
                set(self.workload["devices"]),
            )
            final_rule_count = 0
            for rule_file in final_files:
                final_content = rule_file.read_text(encoding="utf-8")
                self.assertTrue(final_content.strip(), rule_file.name)
                self.assertNotIn("fw 0 0 drop", final_content)
                self.assertNotIn(" drop", final_content)
                final_rule_count += len(final_content.splitlines())
            self.assertEqual(final_rule_count, len(self.workload["rules"]))
            for device in self.workload["devices"]:
                self.assertEqual(
                    (final_rule_dir / device).read_text(encoding="utf-8"),
                    (config / "rule" / device).read_text(encoding="utf-8"),
                    f"the workload should restore the original final FIB for {device}",
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
