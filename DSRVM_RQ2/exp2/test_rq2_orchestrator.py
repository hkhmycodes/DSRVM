"""Correctness and orchestration tests for the fat-tree RQ2 extension."""

import json
from pathlib import Path
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
import multiprocessing

from fat_tree import workload
from rq2_orchestrator import load_workload, _one_run, independent_graph_verdict
from incremental import CumulativeModel
from fec import BitSlicedFECModel, FECMask
from benchmark import build_model


class FatTreeRQ2Test(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workload_obj = workload(4, seed=17, batch_size=3)
        self.path = Path(self.temp.name) / "fat-tree.json"
        self.path.write_text(json.dumps(self.workload_obj), encoding="utf-8")
        self.prepared = load_workload(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_standard_fat_tree_counts(self):
        meta = self.workload_obj["metadata"]
        k = meta["k"]
        self.assertEqual(meta["switches"], 5 * k * k // 4)
        self.assertEqual(meta["edge_switches"], k * k // 2)
        self.assertEqual(meta["aggregation_switches"], k * k // 2)
        self.assertEqual(meta["core_switches"], k * k // 4)
        self.assertEqual(meta["hosts_represented_by_edge_subnets"], k ** 3 // 4)
        self.assertEqual(meta["undirected_switch_links"], k ** 3 // 2)

    def test_initial_and_every_update_batch_match_independent_oracle(self):
        for track in ("reach", "loop"):
            for engine in ("rebuild", "incremental-interval", "incremental-safe-set", "incremental-fec"):
                with self.subTest(track=track, engine=engine):
                    run = _one_run(self.prepared, track, engine, executor=None)
                    self.assertEqual(len(run), 7)  # initial + six atomic batches
                    self.assertTrue(all(row["packet_classes"] >= 2 for row in run))

    def test_loop_is_created_persists_and_is_removed(self):
        run = _one_run(self.prepared, "loop", "rebuild")
        observed = [set(row["verdict"][0]["observations"]) for row in run]
        # The loop may affect only the interval for its destination subnet.
        all_loop_sources = [set(item for part in row["verdict"]
                                for item in part["observations"]) for row in run]
        self.assertFalse(all_loop_sources[0])
        self.assertTrue(all_loop_sources[3])
        self.assertTrue(all_loop_sources[4])
        self.assertTrue(all_loop_sources[5])
        self.assertFalse(all_loop_sources[6])

    def test_fat_tree_k4_matches_original_symbolic_dsrvm_builder(self):
        names = self.prepared["names"]
        ports = self.prepared["port_names"]
        links = self.prepared["links"]
        rules = self.prepared["initial"].copy()
        online = CumulativeModel(names, links, rules, selective=True)
        snapshots = [None] + self.prepared["batches"]
        for step, batch in enumerate(snapshots):
            if batch is not None:
                for operation, rule_id, replacement in batch:
                    if replacement is None:
                        rules.pop(rule_id)
                    else:
                        rules[rule_id] = replacement
                online.apply_batch(batch)
            context, boundaries, symbolic = build_model(names, ports, links, rules)
            self.assertEqual(online.boundaries, boundaries, f"step {step}")
            for header, packet_class in enumerate(online.classes):
                expected_actions = tuple(
                    (symbolic[(header, device)][0][1],
                     symbolic[(header, device)][1])
                    for device in range(context.n)
                )
                self.assertEqual(packet_class.actions, expected_actions,
                                 f"symbolic transition mismatch at step {step}, class {header}")

    def test_parallel_and_serial_orchestration_are_identical(self):
        with ProcessPoolExecutor(max_workers=2,
                                 mp_context=multiprocessing.get_context("spawn")) as executor:
            for track in ("reach", "loop"):
                for engine in ("rebuild", "incremental-interval", "incremental-safe-set"):
                    serial = _one_run(self.prepared, track, engine, executor=None)
                    parallel = _one_run(self.prepared, track, engine, executor=executor)
                    self.assertEqual([x["verdict"] for x in serial],
                                     [x["verdict"] for x in parallel])

    def test_fec_masks_match_symbolic_actions_and_verdicts_after_every_batch(self):
        names = self.prepared["names"]
        links = self.prepared["links"]
        rules = self.prepared["initial"].copy()
        fec = BitSlicedFECModel(
            names, links, rules, self.workload_obj["destination_edges"]
        )
        batches = [None] + self.prepared["batches"]
        for step, batch in enumerate(batches):
            if batch is not None:
                for operation, rule_id, replacement in batch:
                    if replacement is None:
                        rules.pop(rule_id)
                    else:
                        rules[rule_id] = replacement
                fec.apply_batch(batch)

            context, boundaries, symbolic = build_model(
                names, self.prepared["port_names"], links, rules
            )
            self.assertEqual(fec.boundaries, boundaries, f"FEC boundaries at step {step}")
            expected_successor_masks = [{} for _ in names]
            for class_index in range(fec.classes_count):
                actions = fec.actions_at(class_index)
                expected = tuple(
                    (symbolic[(class_index, device)][0][1],
                     symbolic[(class_index, device)][1])
                    for device in range(context.n)
                )
                self.assertEqual(actions, expected,
                                 f"FEC actions at step {step}, class {class_index}")
                for device, (target, _port) in enumerate(actions):
                    self.assertEqual(
                        fec.class_successors[
                            device * fec.classes_count + class_index
                        ], target,
                        f"direct successor mismatch at step {step}, "
                        f"device {device}, class {class_index}",
                    )
                    row = expected_successor_masks[device]
                    row[target] = row.get(target, 0) | (1 << class_index)

            # The cached graph projection must exactly represent every device's
            # successor relation after updates, splits, and boundary merges.
            self.assertEqual(fec.successor_masks, expected_successor_masks)
            full_mask = (1 << fec.classes_count) - 1
            alternating_mask = sum(
                1 << index for index in range(0, fec.classes_count, 2)
            )
            for device, row in enumerate(expected_successor_masks):
                for active in (full_mask, alternating_mask):
                    expected_outgoing = {
                        target: bits & active for target, bits in row.items()
                        if bits & active
                    }
                    actual_outgoing = dict(fec._outgoing_masks(device, active))
                    self.assertEqual(
                        actual_outgoing, expected_outgoing,
                        f"cached outgoing masks at step {step}, device {device}",
                    )

            for track in ("reach", "loop"):
                actual = fec.verdict(track)
                expected = independent_graph_verdict(
                    fec.boundaries, fec, names,
                    self.workload_obj["destination_edges"], track
                )
                self.assertEqual(actual, expected,
                                 f"FEC {track} verdict at step {step}")

            stats = fec.fec_statistics()
            self.assertEqual(
                stats["fec_membership_count"] + stats["fec_fallback_class_assignments"],
                len(names) * fec.classes_count
            )
            self.assertEqual(
                stats["fec_group_count"],
                sum(len(device_fecs) for device_fecs in fec.fecs
                    if device_fecs is not None)
            )

    def test_fec_sparse_and_dense_masks_round_trip(self):
        dense_value = sum(1 << index for index in range(64))
        sparse_value = (1 << 3) | (1 << 1024) | (1 << 4095)
        dense = FECMask.from_int(dense_value, 64)
        sparse = FECMask.from_int(sparse_value, 4096)
        self.assertIsNotNone(dense)
        self.assertIsNotNone(sparse)
        self.assertEqual(dense.to_int(), dense_value)
        self.assertEqual(sparse.to_int(), sparse_value)
        self.assertEqual(dense.count, 64)
        self.assertEqual(sparse.count, 3)
        self.assertEqual(sparse.intersect(1 << 1024), 1 << 1024)
        self.assertFalse(sparse.contains(1023))
        self.assertTrue(sparse.contains(4095))

    def test_packed_fec_updates_only_changed_class_memberships(self):
        from ipaddress import IPv4Network

        names = ["A", "B", "C"]
        links = {(0, 1): 1, (0, 2): 2, (1, 1): 2, (2, 1): 1}
        initial = {
            index: (0, IPv4Network((index << 26, 6)), 1 + (index % 2))
            for index in range(64)
        }
        fec = BitSlicedFECModel(
            names, links, initial, names, fec_min_saving=0.0
        )
        self.assertIsNotNone(fec.fecs[0])
        self.assertGreater(fec.fec_statistics()["fec_group_count"], 0)

        def forbid_full_device_expansion(_device):
            raise AssertionError("packed update expanded a complete device action vector")
        fec._device_actions = forbid_full_device_expansion

        replacement = (0, IPv4Network("0.0.0.0/6"), 2)
        fec.apply_batch([("replace", 0, replacement)])
        self.assertIsNotNone(fec.fecs[0])
        expected_successors = [{} for _ in names]
        for class_index in range(fec.classes_count):
            for device, (target, _port) in enumerate(fec.actions_at(class_index)):
                row = expected_successors[device]
                row[target] = row.get(target, 0) | (1 << class_index)
        self.assertEqual(fec.successor_masks, expected_successors)
        for track in ("reach", "loop"):
            self.assertEqual(
                fec.verdict(track),
                independent_graph_verdict(
                    fec.boundaries, fec, names, names, track
                ),
            )

    def test_fec_uses_compact_fallback_for_low_aggregation_and_updates_it(self):
        from ipaddress import IPv4Network

        names = ["A"] + [f"B{i}" for i in range(8)]
        # Port zero is reserved for the table-miss/drop action in DSRVM.
        # A dense action alphabet makes the packed action-ID fallback smaller
        # than one separate packet-class mask per action.
        links = {(0, port): ((port - 1) % 8) + 1 for port in range(1, 65)}
        initial = {
            index: (0, IPv4Network((index << 26, 6)), index + 1)
            for index in range(64)
        }
        fec = BitSlicedFECModel(names, links, initial, names)
        stats = fec.fec_statistics()
        self.assertGreaterEqual(stats["fec_fallback_device_count"], 1)
        self.assertEqual(stats["fec_fallback_class_assignments"],
                         stats["fec_fallback_device_count"] * fec.classes_count)

        def assert_oracle():
            for device in range(len(names)):
                expected = {}
                for class_index in range(fec.classes_count):
                    target, _port = fec._action_at(device, class_index)
                    expected[target] = expected.get(target, 0) | (1 << class_index)
                self.assertEqual(fec.successor_masks[device], expected)
            for track in ("reach", "loop"):
                self.assertEqual(
                    fec.verdict(track),
                    independent_graph_verdict(
                        fec.boundaries, fec, names, names, track
                    ),
                )

        assert_oracle()

        # The optimized update path must not materialize full device action
        # vectors, even while splitting and collapsing packet-class boundaries.
        def forbid_full_device_expansion(_device):
            raise AssertionError("update path expanded a complete device action vector")
        fec._device_actions = forbid_full_device_expansion

        # Split one destination class and then retire the new boundary.  This
        # exercises fallback action-ID insertion/removal and cache remapping.
        split = (0, IPv4Network("0.0.0.0/7"), 0)
        fec.apply_batch([("replace", 0, split)])
        self.assertIn(1 << 25, fec.boundaries)
        self.assertEqual(fec.boundaries, sorted(set(fec.boundaries)))
        assert_oracle()
        fec.apply_batch([("remove", 0, None)])
        self.assertNotIn(1 << 25, fec.boundaries)
        assert_oracle()

    def test_fec_port_only_changes_do_not_invalidate_graph_verdicts(self):
        # Two distinct output ports may lead to the same successor.  The FEC
        # action signature changes, but loop/reachability semantics do not.
        names = ["A", "B", "C"]
        links = {(0, 1): 1, (0, 2): 1, (1, 1): 2}
        rules = {
            0: (0, __import__("ipaddress").IPv4Network("0.0.0.0/0"), 1),
            1: (1, __import__("ipaddress").IPv4Network("0.0.0.0/0"), 1),
        }
        fec = BitSlicedFECModel(names, links, rules, names)
        before_loop = fec.verdict("loop")
        before_reach = fec.verdict("reach")
        old_successor_index = fec.successor_masks[0]
        replacement = (0, __import__("ipaddress").IPv4Network("0.0.0.0/0"), 2)
        fec.apply_batch([("replace", 0, replacement)])
        self.assertIs(fec.successor_masks[0], old_successor_index)
        self.assertEqual(fec.verdict("loop"), before_loop)
        self.assertEqual(fec.verdict("reach"), before_reach)

    def test_safe_set_is_reported_for_incremental_updates(self):
        run = _one_run(self.prepared, "reach", "incremental-safe-set")
        self.assertTrue(any(row["safe_source_count"] > 0 for row in run[1:]))


    def test_packed_fec_and_successor_indexes_round_trip(self):
        from fec import PackedFEC, PackedSuccessorIndex

        mapping = {
            (1, 2): (1 << 0) | (1 << 7) | (1 << 12),
            (3, 4): (1 << 2) | (1 << 11),
        }
        packed = PackedFEC.from_mapping(mapping, 13)
        self.assertEqual(dict(packed.items()), mapping)
        self.assertEqual(sum(bin(mask).count("1") for mask in packed.values()), 5)
        self.assertLess(
            packed.storage_bytes,
            sum(
                __import__("sys").getsizeof(key)
                + __import__("sys").getsizeof(mask)
                for key, mask in mapping.items()
            ) + __import__("sys").getsizeof(mapping),
        )

        successors = {1: (1 << 0) | (1 << 4), 5: (1 << 2) | (1 << 12)}
        index = PackedSuccessorIndex.from_mapping(successors, 13)
        self.assertEqual(dict(index.items()), successors)
        self.assertEqual(index.get(1), successors[1])
        self.assertEqual(index.get(9), 0)
        self.assertIn(5, index)
        inserted = index.insert_class_bit(4, 14)
        self.assertEqual(
            dict(inserted.items()),
            {1: (1 << 0) | (1 << 5), 5: (1 << 2) | (1 << 13)},
        )
        deleted = inserted.delete_class_bit(4, 13)
        self.assertEqual(dict(deleted.items()), successors)



if __name__ == "__main__":
    unittest.main()
