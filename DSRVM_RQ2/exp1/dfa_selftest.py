"""Unit and equivalence tests for the RQ1 DFA trace monitor.

Run from this directory with:
    python dfa_selftest.py
"""
from itertools import product
import unittest

from common import (
    Intent,
    pred_any,
    pred_blackhole_free,
    pred_loop_free,
    pred_reach,
    pred_reach_avoid,
)
from dfa import (
    DFA,
    DFAEvaluationError,
    DFAValidationError,
    TraceDFAMonitor,
)
from oracle import trace_accepts_independent
from dfa_properties import (
    dfa_any,
    dfa_blackhole_free,
    dfa_loop_free,
    dfa_reach,
    dfa_reach_avoid,
    dfa_ordered_waypoints,
    dfa_bounded_visits,
)


def reference_accepts(dfa, word):
    """Small reference interpreter kept separate from DFA.accepts()."""
    state = dfa.start_state
    for symbol in word:
        if symbol not in dfa.alphabet:
            raise DFAEvaluationError("unknown symbol in reference evaluator")
        state = dfa.transitions[(state, symbol)]
    return state in dfa.accepting_states


def all_trace_words(device_ids, max_device_count=4):
    for count in range(1, max_device_count + 1):
        for devices in product(device_ids, repeat=count):
            for outcome in ("reach", "drop", "loop"):
                yield devices, outcome


class TestDFAValidation(unittest.TestCase):
    def setUp(self):
        self.devices = (0, 1, 2)
        self.alphabet = self.devices + ("reach", "drop", "loop")

    def test_incomplete_transition_table_is_rejected(self):
        with self.assertRaises(DFAValidationError):
            DFA.from_rows(
                "incomplete", ("q0",), self.alphabet, "q0", ("q0",),
                (("q0", 0, "q0"),),
            )

    def test_duplicate_transition_is_rejected(self):
        rows = [("q0", symbol, "q0") for symbol in self.alphabet]
        rows.append(("q0", 0, "q0"))
        with self.assertRaises(DFAValidationError):
            DFA.from_rows("duplicate", ("q0",), self.alphabet, "q0", ("q0",), rows)

    def test_unknown_destination_is_rejected(self):
        rows = [("q0", symbol, "missing") for symbol in self.alphabet]
        with self.assertRaises(DFAValidationError):
            DFA.from_rows("bad-destination", ("q0",), self.alphabet,
                          "q0", ("q0",), rows)

    def test_json_round_trip(self):
        dfa = dfa_reach(self.devices)
        restored = DFA.from_dict(dfa.to_dict())
        for devices, outcome in all_trace_words(self.devices, 2):
            word = devices + (outcome,)
            self.assertEqual(dfa.accepts(word), restored.accepts(word))


class TestBuiltInPredicateEquivalence(unittest.TestCase):
    def setUp(self):
        self.devices = (0, 1, 2)
        self.dfas = (
            (dfa_reach(self.devices), pred_reach()),
            (dfa_reach_avoid(self.devices, 1), pred_reach_avoid(1)),
            (dfa_loop_free(self.devices), pred_loop_free()),
            (dfa_blackhole_free(self.devices), pred_blackhole_free()),
            (dfa_any(self.devices), pred_any()),
        )

    def test_all_builtins_match_legacy_predicates(self):
        for devices, outcome in all_trace_words(self.devices, 4):
            states = tuple((0, device) for device in devices)
            word = devices + (outcome,)
            for dfa, predicate in self.dfas:
                with self.subTest(dfa=dfa.name, word=word):
                    self.assertEqual(
                        dfa.accepts_trace(states, outcome),
                        bool(predicate(word)),
                    )

    def test_production_and_reference_evaluators_agree(self):
        for dfa, _ in self.dfas:
            intent = Intent(
                Ctr=(), S=(), T=frozenset(), trace_dfa=dfa,
                label="reference-check",
            )
            for devices, outcome in all_trace_words(self.devices, 3):
                word = devices + (outcome,)
                states = tuple((0, device) for device in devices)
                self.assertEqual(
                    dfa.accepts(word),
                    reference_accepts(dfa, word),
                    (dfa.name, word),
                )
                self.assertEqual(
                    dfa.accepts_trace(states, outcome),
                    trace_accepts_independent(intent, states, outcome),
                    (dfa.name, word, "procedural reference"),
                )

    def test_trace_dfa_can_be_attached_to_intent(self):
        dfa = dfa_reach(self.devices)
        intent = Intent(
            Ctr=(), S=((0, 0),), T=frozenset(), trace_dfa=dfa,
            label="DFA reach",
        )
        self.assertTrue(intent.accepts_trace(((0, 0), (0, 1)), "reach"))
        self.assertFalse(intent.accepts_trace(((0, 0), (0, 1)), "drop"))

    def test_intent_requires_exactly_one_monitor(self):
        with self.assertRaises(ValueError):
            Intent(Ctr=(), S=(), T=frozenset())
        with self.assertRaises(ValueError):
            Intent(
                Ctr=(), S=(), T=frozenset(),
                trace_pred=pred_any(), trace_dfa=dfa_any(self.devices),
            )


class TestAdditionalDFAProperties(unittest.TestCase):
    def setUp(self):
        self.devices = (0, 1, 2, 3)

    def test_ordered_waypoints_accepts_and_rejects(self):
        dfa = dfa_ordered_waypoints(self.devices, first=1, second=2)
        accepted = ((0, 1, 3, 2, 0), "reach")
        rejected_wrong_order = ((0, 2, 1, 0), "reach")
        rejected_drop = ((0, 1, 2, 0), "drop")
        devices, outcome = accepted
        states = tuple((0, device) for device in devices)
        self.assertTrue(dfa.accepts_trace(states, outcome))
        for devices, outcome in (rejected_wrong_order, rejected_drop):
            states = tuple((0, device) for device in devices)
            self.assertFalse(dfa.accepts_trace(states, outcome))

    def test_bounded_visits_accepts_and_rejects(self):
        dfa = dfa_bounded_visits(self.devices, monitored_dev=1, max_visits=2)
        accepted = ((0, 1, 2, 1, 3), "reach")
        rejected_third_visit = ((0, 1, 2, 1, 1, 3), "reach")
        rejected_non_reach = ((0, 1, 2), "drop")
        devices, outcome = accepted
        states = tuple((0, device) for device in devices)
        self.assertTrue(dfa.accepts_trace(states, outcome))
        for devices, outcome in (rejected_third_visit, rejected_non_reach):
            states = tuple((0, device) for device in devices)
            self.assertFalse(dfa.accepts_trace(states, outcome))


class TestTraceMonitorProtocol(unittest.TestCase):
    def setUp(self):
        self.dfa = dfa_reach((0, 1, 2))

    def test_unknown_symbol_is_rejected(self):
        with self.assertRaises(DFAEvaluationError):
            self.dfa.accepts((0, 99, "reach"))

    def test_trace_requires_terminal_outcome(self):
        monitor = TraceDFAMonitor(self.dfa)
        monitor.visit_device(0)
        with self.assertRaises(DFAEvaluationError):
            monitor.finish("unknown")

    def test_second_terminal_is_rejected(self):
        monitor = TraceDFAMonitor(self.dfa)
        monitor.visit_device(0)
        self.assertTrue(monitor.finish("reach"))
        with self.assertRaises(DFAEvaluationError):
            monitor.finish("drop")

    def test_device_after_finalization_is_rejected(self):
        monitor = TraceDFAMonitor(self.dfa)
        monitor.visit_device(0)
        monitor.finish("reach")
        with self.assertRaises(DFAEvaluationError):
            monitor.visit_device(1)

    def test_empty_trace_is_rejected(self):
        monitor = TraceDFAMonitor(self.dfa)
        with self.assertRaises(DFAEvaluationError):
            monitor.finish("reach")


if __name__ == "__main__":
    unittest.main(verbosity=2)
