"""Tests for controlled destination-prefix multiplicity workloads."""

import unittest
from fec_stress_workload import expand_prefixes


class PrefixMultiplicityTest(unittest.TestCase):
    def fixture(self):
        return {
            "metadata": {
                "k": 4, "seed": 7, "impact_batch_size": 1,
                "destination_subnets": 1,
                "hosts_represented_by_edge_subnets": 2,
            },
            "devices": ["edge", "agg"],
            "destination_edges": ["edge"],
            "links": [{"src": "edge", "port": "agg", "dst": "agg"}],
            "rules": [
                {"id": 10, "device": "agg", "prefix": "10.0.0.0/24", "out": "edge"}
            ],
            "event_batches": [
                {"id": "drop", "kind": "drop", "updates": [
                    {"op": "replace", "rule": {
                        "id": 10, "device": "agg", "prefix": "10.0.0.0/24", "out": None
                    }}
                ]}
            ],
            "updates": [],
        }

    def test_subprefixes_are_disjoint_and_keep_actions(self):
        base = self.fixture()
        result = expand_prefixes(base, 4)
        self.assertEqual(
            [r["prefix"] for r in result["rules"]],
            ["10.0.0.0/26", "10.0.0.64/26", "10.0.0.128/26", "10.0.0.192/26"],
        )
        self.assertEqual([r["out"] for r in result["rules"]], ["edge"] * 4)
        self.assertEqual(len({r["id"] for r in result["rules"]}), 4)
        self.assertEqual(result["metadata"]["destination_subnets"], 4)
        self.assertEqual(result["event_batches"][0]["updates"][0]["rule"]["prefix"], "10.0.0.0/26")
        self.assertEqual(base["rules"][0]["prefix"], "10.0.0.0/24")

    def test_one_is_deep_copy(self):
        base = self.fixture()
        result = expand_prefixes(base, 1)
        self.assertEqual(result["rules"], base["rules"])
        self.assertIsNot(result, base)

    def test_only_powers_of_two_are_accepted(self):
        with self.assertRaises(ValueError):
            expand_prefixes(self.fixture(), 3)

    def test_prefix_exhaustion_is_rejected(self):
        base = self.fixture()
        base["rules"][0]["prefix"] = "10.0.0.0/31"
        with self.assertRaises(ValueError):
            expand_prefixes(base, 4)


if __name__ == "__main__":
    unittest.main()
