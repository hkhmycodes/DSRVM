"""Unit and equivalence tests for the RQ1 DFA trace monitor.

Run from this directory with:
    python dfa_selftest.py
"""
from itertools import product
import unittest

import checks
import dsrvm
import oracle
from common import (
    Context,
    Rule,
    Snapshot,
    Intent,
    default_link,
    identity_rewrite,
    with_table_miss,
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


class TestNetworkLevelDFAProperties(unittest.TestCase):
    def _ordered_instance(self, route):
        # Device IDs: 0=source, 1=waypoint A, 2=waypoint B, 3=target.
        ctx = Context(
            b=1,
            devices=("source", "waypoint_A", "waypoint_B", "target"),
            ports=(("out",), ("out",), ("out",), ()),
        )
        out_ports = [ctx.port_of[(device, "out")] for device in range(3)]
        physical = {
            (0, out_ports[0]): route[1],
            (1, out_ports[1]): route[2],
            (2, out_ports[2]): route[3],
        }
        rules = tuple(
            Rule(
                rid=100 + device,
                device=device,
                match_lits=(),
                rewrite=identity_rewrite(ctx.b),
                port=out_ports[device],
                priority=100,
            )
            for device in range(3)
        )
        snap = Snapshot(
            rules=with_table_miss(ctx, rules),
            link=default_link(ctx, physical),
            physical=physical,
        )
        intent = Intent(
            Ctr=(),
            S=((0, 0),),
            T=frozenset(((0, 3),)),
            trace_dfa=dfa_ordered_waypoints(ctx.dsink, first=1, second=2),
            label="ordered waypoint traversal",
        )
        return ctx, snap, intent

    def _bounded_instance(self, allow_only_two_visits):
        # The two-bit header is a phase counter. Re-entering device 1 with a
        # different header is a distinct concrete state, so trace loop
        # detection does not truncate the visit sequence.
        ctx = Context(
            b=2,
            devices=("source", "monitored", "branch", "target"),
            ports=(("out",), ("out",), ("back", "exit"), ()),
        )
        p_source = ctx.port_of[(0, "out")]
        p_monitor = ctx.port_of[(1, "out")]
        p_back = ctx.port_of[(2, "back")]
        p_exit = ctx.port_of[(2, "exit")]

        def fixed_header(value):
            return tuple(("const", (value >> bit) & 1) for bit in range(2))

        rules = [
            Rule(200, 0, (), identity_rewrite(2), p_source, 100),
            Rule(201, 1, ((0, 0), (1, 0)), identity_rewrite(2), p_monitor, 100),
            Rule(202, 1, ((0, 1), (1, 0)), identity_rewrite(2), p_monitor, 100),
            Rule(203, 1, ((0, 0), (1, 1)), identity_rewrite(2), p_monitor, 100),
            # First visit at branch: send header 0 back to the monitored device
            # while changing the header to 1.
            Rule(204, 2, ((0, 0), (1, 0)), fixed_header(1), p_back, 100),
        ]
        if allow_only_two_visits:
            # At the second monitored-device visit, leave for the target.
            rules.extend((
                Rule(205, 2, ((0, 1), (1, 0)), fixed_header(1), p_exit, 100),
            ))
            target_header = 1
        else:
            # At the second branch visit, return for a third monitored-device
            # visit, now with header 2; then leave for the target.
            rules.extend((
                Rule(205, 2, ((0, 1), (1, 0)), fixed_header(2), p_back, 100),
                Rule(206, 2, ((0, 0), (1, 1)), fixed_header(2), p_exit, 100),
            ))
            target_header = 2

        physical = {
            (0, p_source): 1,
            (1, p_monitor): 2,
            (2, p_back): 1,
            (2, p_exit): 3,
        }
        snap = Snapshot(
            rules=with_table_miss(ctx, tuple(rules)),
            link=default_link(ctx, physical),
            physical=physical,
        )
        intent = Intent(
            Ctr=(),
            S=((0, 0),),
            T=frozenset(((target_header, 3),)),
            trace_dfa=dfa_bounded_visits(
                ctx.dsink, monitored_dev=1, max_visits=2),
            label="bounded monitored-device visits",
        )
        return ctx, snap, intent

    def test_ordered_waypoint_through_rq1_verifier(self):
        for route, expected in (((0, 1, 2, 3), True),
                                ((0, 2, 1, 3), False)):
            ctx, snap, intent = self._ordered_instance(route)
            actual = dsrvm.verify(ctx, snap, intent)
            reference = oracle.verify(ctx, snap, intent)
            with self.subTest(route=route):
                self.assertEqual(actual.valid, expected)
                self.assertEqual(checks.compare_verdicts(actual, reference), "")

    def test_bounded_visits_through_rq1_verifier(self):
        for two_visits, expected in ((True, True), (False, False)):
            ctx, snap, intent = self._bounded_instance(two_visits)
            actual = dsrvm.verify(ctx, snap, intent)
            reference = oracle.verify(ctx, snap, intent)
            with self.subTest(two_visits=two_visits):
                self.assertEqual(actual.valid, expected)
                self.assertEqual(oracle.compare_verdicts(actual, reference), "")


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
