"""Regression checks against DSRVM's symbolic rebuild implementation."""

from bisect import bisect_right
import random
import unittest

from benchmark import build_model, prepare, run_once
from incremental import CumulativeModel
from fec import BitSlicedFECModel, PackedSuccessorIndex
from fec_cached_successors import BitSlicedFECModel as CachedSuccessorFECModel


def make_rule(rule_id, device, prefix, out):
    return {"id": rule_id, "device": device, "prefix": prefix, "out": out}


def example(rules, updates):
    return {
        "devices": ["A", "B", "C"],
        "links": [
            {"src": "A", "port": "ab", "dst": "B"},
            {"src": "A", "port": "ac", "dst": "C"},
            {"src": "B", "port": "bc", "dst": "C"},
            {"src": "C", "port": "ca", "dst": "A"},
        ],
        "rules": rules,
        "updates": updates,
    }


class CumulativeVerificationTest(unittest.TestCase):
    def assert_matches_rebuild(self, workload):
        prepared = prepare(workload)
        names, ports, links, initial, updates = prepared
        cumulative = CumulativeModel(names, links, initial)
        fec = BitSlicedFECModel(names, links, initial, names)
        rules = initial.copy()
        for step, update in enumerate([None, *updates]):
            old_boundaries = cumulative.boundaries.copy()
            old_classes = cumulative.classes.copy()
            if update is not None:
                _, rule_id, replacement = update
                if replacement is None:
                    del rules[rule_id]
                else:
                    rules[rule_id] = replacement
                impacts = cumulative.apply(update, audit=True)
                fec.apply(update)
                for impact in impacts:
                    address = impact["start"]
                    old_index = bisect_right(old_boundaries, address) - 1
                    new_index = bisect_right(cumulative.boundaries, address) - 1
                    old_actions = old_classes[old_index].actions
                    new_actions = cumulative.classes[new_index].actions
                    changed = {device for device, (old, new) in
                               enumerate(zip(old_actions, new_actions)) if old[0] != new[0]}
                    expected_sources = set()
                    for actions in (old_actions, new_actions):
                        for source in range(len(names)):
                            current, seen = source, set()
                            while current != len(names) and current not in seen:
                                if current in changed:
                                    expected_sources.add(names[source])
                                    break
                                seen.add(current)
                                current = actions[current][0]
                    self.assertEqual(set(impact["safe_sources"]), expected_sources)
            context, boundaries, expected = build_model(names, ports, links, rules)
            self.assertEqual(cumulative.boundaries, boundaries, f"step {step}")
            self.assertEqual(fec.boundaries, boundaries, f"FEC boundary mismatch at step {step}")
            for header, packet_class in enumerate(cumulative.classes):
                actions = tuple((expected[header, device][0][1], expected[header, device][1])
                                for device in range(context.n))
                self.assertEqual(packet_class.actions, actions, f"step {step}, class {header}")
                self.assertEqual(fec.actions_at(header), actions,
                                 f"FEC action mismatch at step {step}, class {header}")

            for track in ("reach", "loop"):
                self.assertEqual(fec.verdict(track), cumulative.verdict(track),
                                 f"FEC {track} mismatch at step {step}")

        for track in ("reach", "loop"):
            cumulative_samples = run_once(prepared, track)
            rebuild_samples = run_once(prepared, track, engine="rebuild")
            for actual, expected in zip(cumulative_samples, rebuild_samples):
                for field in ("rule_count", "packet_classes", "verdict"):
                    self.assertEqual(actual[field], expected[field], f"{track}, step {actual['index']}")

    def test_overlap_tie_breaking_and_replacement_across_devices(self):
        initial = [
            make_rule(5, "A", "0.0.0.0/0", "ab"),
            make_rule(4, "A", "128.0.0.0/1", "ac"),
            make_rule(1, "A", "128.0.0.0/1", "ab"),
            make_rule(6, "B", "0.0.0.0/0", "bc"),
            make_rule(7, "C", "0.0.0.0/0", "ca"),
        ]
        updates = [
            {"op": "remove", "id": 1},
            {"op": "replace", "rule": make_rule(4, "B", "255.255.255.255/32", None)},
            {"op": "add", "rule": make_rule(1, "A", "0.0.0.0/32", None)},
            {"op": "remove", "id": 4},
            {"op": "remove", "id": 1},
            {"op": "replace", "rule": initial[-1]},
            *({"op": "remove", "id": rule["id"]} for rule in (initial[0], *initial[3:])),
        ]
        self.assert_matches_rebuild(example(initial, updates))

    def test_random_online_updates(self):
        rng = random.Random(4808)
        locations = {"A": [None, "ab", "ac"], "B": [None, "bc"], "C": [None, "ca"]}
        prefixes = ["0.0.0.0/0", "0.0.0.0/1", "128.0.0.0/1", "192.0.0.0/2",
                    "64.0.0.0/2", "0.0.0.0/32", "255.255.255.255/32"]

        def random_rule(rule_id):
            device = rng.choice(list(locations))
            return make_rule(rule_id, device, rng.choice(prefixes), rng.choice(locations[device]))

        for trial in range(10):
            with self.subTest(trial=trial):
                initial = [random_rule(rule_id) for rule_id in range(3)]
                active, updates = {0, 1, 2}, []
                for _ in range(12):
                    rule_id = rng.randrange(7)
                    if rule_id in active and rng.random() < 0.5:
                        updates.append({"op": "remove", "id": rule_id})
                        active.remove(rule_id)
                    else:
                        operation = "replace" if rule_id in active else "add"
                        updates.append({"op": operation, "rule": random_rule(rule_id)})
                        active.add(rule_id)
                self.assert_matches_rebuild(example(initial, updates))

    def test_fec_policy_threshold_preserves_semantics(self):
        workload = example([
            make_rule(0, "A", "0.0.0.0/0", "ab"),
            make_rule(1, "B", "0.0.0.0/0", "bc"),
            make_rule(2, "C", "0.0.0.0/0", "ca"),
            make_rule(3, "A", "128.0.0.0/1", "ac"),
            make_rule(4, "B", "64.0.0.0/2", None),
        ], [])
        names, _ports, links, initial, _updates = prepare(workload)
        models = [
            BitSlicedFECModel(names, links, initial, names, fec_min_saving=value)
            for value in (0.0, 0.20, 0.40, 1.0)
        ]
        reference = models[0]
        group_counts = [
            model.fec_statistics()["fec_group_count"] for model in models
        ]
        fallback_counts = [
            model.fec_statistics()["fec_fallback_device_count"] for model in models
        ]
        self.assertEqual(group_counts, sorted(group_counts, reverse=True))
        self.assertEqual(fallback_counts, sorted(fallback_counts))
        for model in models[1:]:
            self.assertEqual(model.boundaries, reference.boundaries)
            for class_index in range(model.classes_count):
                self.assertEqual(model.actions_at(class_index),
                                 reference.actions_at(class_index))
            for track in ("reach", "loop"):
                self.assertEqual(model.verdict(track), reference.verdict(track))
        self.assertEqual(
            models[-1].fec_statistics()["fec_fallback_device_count"], len(names)
        )

    def test_packed_successor_merge_matches_dictionary_union(self):
        old = PackedSuccessorIndex.from_mapping({1: 0b0011, 4: 0b1100, 9: 0b0101}, 4)
        new = PackedSuccessorIndex.from_mapping({2: 0b0001, 4: 0b1010, 8: 0b1000}, 4)
        merged = list(old.iter_merged(new))
        self.assertEqual(
            merged,
            [
                (1, 0b0011, 0),
                (2, 0, 0b0001),
                (4, 0b1100, 0b1010),
                (8, 0, 0b1000),
                (9, 0b0101, 0),
            ],
        )
        common = 0
        for _target, old_mask, new_mask in merged:
            common |= old_mask & new_mask
        self.assertEqual(common, 0b1000)

        moved = old.replace_class_targets({0: (1, 4)})
        self.assertEqual(
            dict(moved.items()),
            {1: 1 << 4, 4: (1 << 0) | (1 << 2) | (1 << 12), 9: 0b0101},
        )
        self.assertIs(old.replace_class_targets({0: (1, 1)}), old)

    def test_atomic_batch_matches_rebuild_after_multiple_partition_changes(self):
        initial = [
            make_rule(0, "A", "0.0.0.0/0", "ab"),
            make_rule(1, "B", "0.0.0.0/0", "bc"),
            make_rule(2, "C", "0.0.0.0/0", "ca"),
        ]
        updates = [
            {"op": "add", "rule": make_rule(3, "A", "0.0.0.0/2", "ac")},
            {"op": "add", "rule": make_rule(4, "B", "128.0.0.0/2", None)},
            {"op": "add", "rule": make_rule(5, "C", "192.0.0.0/3", "ca")},
        ]
        prepared = prepare(example(initial, updates))
        names, _ports, links, starting_rules, parsed_updates = prepared
        fec = BitSlicedFECModel(names, links, starting_rules, names)
        cached = CachedSuccessorFECModel(names, links, starting_rules, names)
        cumulative = CumulativeModel(names, links, starting_rules)
        fec.apply_batch(parsed_updates)
        cached.apply_batch(parsed_updates)
        cumulative.apply_batch(parsed_updates)
        self.assertEqual(fec.boundaries, cumulative.boundaries)
        for class_index, packet_class in enumerate(cumulative.classes):
            self.assertEqual(fec.actions_at(class_index), packet_class.actions)
            self.assertEqual(cached.actions_at(class_index), packet_class.actions)
        for track in ("reach", "loop"):
            expected = cumulative.verdict(track)
            self.assertEqual(fec.verdict(track), expected)
            self.assertEqual(cached.verdict(track), expected)

        # Remove several prefixes in one atomic batch to exercise batched merges.
        removals = [("remove", 3, None), ("remove", 4, None), ("remove", 5, None)]
        fec.apply_batch(removals)
        cached.apply_batch(removals)
        cumulative.apply_batch(removals)
        self.assertEqual(fec.boundaries, cumulative.boundaries)
        for class_index, packet_class in enumerate(cumulative.classes):
            self.assertEqual(fec.actions_at(class_index), packet_class.actions)
            self.assertEqual(cached.actions_at(class_index), packet_class.actions)
        for track in ("reach", "loop"):
            expected = cumulative.verdict(track)
            self.assertEqual(fec.verdict(track), expected)
            self.assertEqual(cached.verdict(track), expected)

    def test_verdicts_do_not_share_mutable_observations(self):
        workload = example([make_rule(0, "A", "0.0.0.0/0", "ab")], [])
        names, _, links, initial, _ = prepare(workload)
        cumulative = CumulativeModel(names, links, initial)
        first = cumulative.verdict("reach")
        first[0]["observations"][0][1] = "C"
        self.assertEqual(cumulative.verdict("reach")[0]["observations"], [["A", "B"]])

    def test_fill_cache_then_apply_multiple_updates_before_reading(self):
        workload = example([
            make_rule(0, "A", "0.0.0.0/0", "ab"),
            make_rule(1, "B", "0.0.0.0/0", "bc"),
        ], [
            {"op": "add", "rule": make_rule(2, "C", "128.0.0.0/1", "ca")},
            {"op": "add", "rule": make_rule(3, "C", "0.0.0.0/1", "ca")},
            {"op": "remove", "id": 2},
            {"op": "remove", "id": 3},
        ])
        prepared = prepare(workload)
        names, _, links, initial, updates = prepared
        cumulative = CumulativeModel(names, links, initial)
        for track in ("reach", "loop"):
            cumulative.verdict(track)
        for update in updates:
            cumulative.apply(update)
        for track in ("reach", "loop"):
            expected = run_once(prepared, track, engine="rebuild")[-1]["verdict"]
            self.assertEqual(cumulative.verdict(track), expected)

    def test_safe_set_excludes_downstream_and_other_components(self):
        workload = {
            "devices": ["A", "B", "C", "D", "E"],
            "links": [{"src": src, "dst": dst, "port": dst} for src, dst in
                      (("A", "B"), ("B", "C"), ("C", "A"), ("D", "E"))],
            "rules": [make_rule(0, "A", "0.0.0.0/0", "B"),
                      make_rule(1, "B", "0.0.0.0/0", "C"),
                      make_rule(2, "D", "0.0.0.0/0", "E")],
            "updates": [
                {"op": "add", "rule": make_rule(3, "C", "128.0.0.0/1", "A")},
                {"op": "add", "rule": make_rule(4, "C", "128.0.0.0/1", None)},
                {"op": "remove", "id": 3},
                {"op": "remove", "id": 1},
            ],
        }
        names, _, links, initial, updates = prepare(workload)
        model = CumulativeModel(names, links, initial)
        model.verdict("loop")
        for update, expected in zip(updates, [["A", "B", "C"], [], ["A", "B", "C"], ["A", "B"]]):
            impacts = model.apply(update, audit=True)
            self.assertEqual(sorted({name for row in impacts for name in row["safe_sources"]}), expected)
        self.assert_matches_rebuild(workload)


if __name__ == "__main__":
    unittest.main()
