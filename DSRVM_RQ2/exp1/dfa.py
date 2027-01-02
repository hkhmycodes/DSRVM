"""Deterministic finite automata for RQ1 trace-intent verification.

Trace alphabets use integer device identifiers (including the sink) and the
three terminal symbols: "reach", "drop", and "loop".
"""
from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Dict, FrozenSet, Iterable, Mapping, Sequence, Tuple, Union


TraceSymbol = Union[int, str]
DFAState = str
TERMINAL_SYMBOLS = frozenset(("reach", "drop", "loop"))


class DFAValidationError(ValueError):
    """Raised when a DFA declaration is malformed or incomplete."""


class DFAEvaluationError(ValueError):
    """Raised when a word cannot be evaluated over the declared alphabet."""


def _symbol_sort_key(symbol: TraceSymbol):
    if isinstance(symbol, int) and not isinstance(symbol, bool):
        return (0, symbol)
    return (1, str(symbol))


@dataclass(frozen=True)
class DFA:
    """A complete deterministic finite automaton.

    The transition table is keyed by (state, symbol). States are non-empty
    strings. Trace symbols are integer device IDs or terminal outcome strings.
    """

    states: FrozenSet[DFAState]
    alphabet: FrozenSet[TraceSymbol]
    start_state: DFAState
    accepting_states: FrozenSet[DFAState]
    transitions: Mapping[Tuple[DFAState, TraceSymbol], DFAState]
    name: str = "dfa"

    def __post_init__(self):
        raw_states = tuple(self.states)
        raw_alphabet = tuple(self.alphabet)
        states = frozenset(raw_states)
        alphabet = frozenset(raw_alphabet)
        accepting = frozenset(self.accepting_states)

        if not states:
            raise DFAValidationError("the DFA must declare at least one state")
        if len(states) != len(raw_states):
            raise DFAValidationError("duplicate DFA state identifiers")
        if any(not isinstance(q, str) or not q for q in states):
            raise DFAValidationError("DFA state identifiers must be non-empty strings")
        if not alphabet:
            raise DFAValidationError("the DFA alphabet must not be empty")
        if len(alphabet) != len(raw_alphabet):
            raise DFAValidationError("duplicate alphabet symbols")
        for symbol in alphabet:
            if isinstance(symbol, bool) or not isinstance(symbol, (int, str)):
                raise DFAValidationError(
                    "alphabet symbols must be integer device IDs or strings")
            if isinstance(symbol, str) and not symbol:
                raise DFAValidationError("string alphabet symbols must not be empty")
        if self.start_state not in states:
            raise DFAValidationError("start state is not declared in Q")
        unknown_accepting = accepting - states
        if unknown_accepting:
            raise DFAValidationError(
                "accepting states are not declared: {}".format(
                    sorted(unknown_accepting)))

        table = dict(self.transitions)
        for key, destination in table.items():
            if not isinstance(key, tuple) or len(key) != 2:
                raise DFAValidationError(
                    "transition keys must be (state, symbol) pairs")
            source, symbol = key
            if source not in states:
                raise DFAValidationError(
                    "transition source {!r} is not declared".format(source))
            if symbol not in alphabet:
                raise DFAValidationError(
                    "transition symbol {!r} is outside the alphabet".format(symbol))
            if destination not in states:
                raise DFAValidationError(
                    "transition destination {!r} is not declared".format(
                        destination))

        expected = {(q, symbol) for q in states for symbol in alphabet}
        actual = set(table)
        missing = expected - actual
        extra = actual - expected
        if missing:
            sample = sorted(missing, key=lambda x: (x[0], _symbol_sort_key(x[1])))[:5]
            raise DFAValidationError(
                "transition function is incomplete; missing {} ({} total)".format(
                    sample, len(missing)))
        if extra:
            raise DFAValidationError(
                "transition table contains {} undeclared state/symbol pairs".format(
                    len(extra)))

        object.__setattr__(self, "states", states)
        object.__setattr__(self, "alphabet", alphabet)
        object.__setattr__(self, "accepting_states", accepting)
        object.__setattr__(self, "transitions", MappingProxyType(table))

    @classmethod
    def from_rows(cls, name: str, states: Sequence[DFAState],
                  alphabet: Sequence[TraceSymbol], start_state: DFAState,
                  accepting_states: Sequence[DFAState],
                  transition_rows: Iterable[Tuple[DFAState, TraceSymbol, DFAState]]):
        """Construct from rows and detect duplicates before making a dict."""
        state_list = tuple(states)
        alphabet_list = tuple(alphabet)
        if len(set(state_list)) != len(state_list):
            raise DFAValidationError("duplicate DFA state identifiers")
        if len(set(alphabet_list)) != len(alphabet_list):
            raise DFAValidationError("duplicate alphabet symbols")

        table: Dict[Tuple[DFAState, TraceSymbol], DFAState] = {}
        for row in transition_rows:
            if len(row) != 3:
                raise DFAValidationError(
                    "each transition row must contain source, symbol, destination")
            source, symbol, destination = row
            key = (source, symbol)
            if key in table:
                raise DFAValidationError(
                    "duplicate transition for state/symbol pair {!r}".format(key))
            table[key] = destination
        return cls(
            states=frozenset(state_list),
            alphabet=frozenset(alphabet_list),
            start_state=start_state,
            accepting_states=frozenset(accepting_states),
            transitions=table,
            name=name,
        )

    @classmethod
    def from_dict(cls, data: Mapping):
        """Load a JSON-compatible DFA declaration."""
        rows = data.get("transitions")
        if not isinstance(rows, list):
            raise DFAValidationError("serialized transitions must be a list")
        return cls.from_rows(
            name=data.get("name", "dfa"),
            states=data.get("states", ()),
            alphabet=data.get("alphabet", ()),
            start_state=data.get("start_state"),
            accepting_states=data.get("accepting_states", ()),
            transition_rows=(
                (row["from"], row["symbol"], row["to"]) for row in rows
            ),
        )

    def to_dict(self) -> dict:
        """Return a stable JSON-compatible declaration."""
        rows = [
            {"from": source, "symbol": symbol, "to": destination}
            for (source, symbol), destination in self.transitions.items()
        ]
        rows.sort(key=lambda row: (
            row["from"], _symbol_sort_key(row["symbol"]), row["to"]))
        return {
            "name": self.name,
            "states": sorted(self.states),
            "alphabet": sorted(self.alphabet, key=_symbol_sort_key),
            "start_state": self.start_state,
            "accepting_states": sorted(self.accepting_states),
            "transitions": rows,
        }

    def validate_trace_alphabet(self):
        """Require the RQ1 device/outcome alphabet used by trace words."""
        missing = TERMINAL_SYMBOLS - self.alphabet
        if missing:
            raise DFAValidationError(
                "trace DFA is missing terminal symbols: {}".format(
                    sorted(missing)))
        device_symbols = self.alphabet - TERMINAL_SYMBOLS
        if not device_symbols:
            raise DFAValidationError(
                "trace DFA must declare at least one integer device identifier")
        if any(isinstance(symbol, bool) or not isinstance(symbol, int)
               for symbol in device_symbols):
            raise DFAValidationError(
                "non-terminal trace symbols must be integer device identifiers")

    def new_monitor(self):
        return DFAMonitor(self)

    def accepts(self, symbols: Iterable[TraceSymbol]) -> bool:
        """Evaluate a word by consuming its symbols sequentially."""
        monitor = self.new_monitor()
        for symbol in symbols:
            monitor.consume(symbol)
        return monitor.accepted

    def accepts_trace(self, states, outcome: str) -> bool:
        """Evaluate an RQ1 trace without materializing a separate trace word."""
        monitor = TraceDFAMonitor(self)
        for state in states:
            if not isinstance(state, (tuple, list)) or len(state) < 2:
                raise DFAEvaluationError(
                    "trace states must contain at least (header, device)")
            monitor.visit_device(state[1])
        return monitor.finish(outcome)


class DFAMonitor:
    """Incremental DFA evaluator holding only the current automaton state."""

    __slots__ = ("dfa", "state", "symbols_consumed")

    def __init__(self, dfa: DFA):
        self.dfa = dfa
        self.state = dfa.start_state
        self.symbols_consumed = 0

    def consume(self, symbol: TraceSymbol):
        if symbol not in self.dfa.alphabet:
            raise DFAEvaluationError(
                "symbol {!r} is outside DFA alphabet {!r}".format(
                    symbol, self.dfa.name))
        key = (self.state, symbol)
        try:
            self.state = self.dfa.transitions[key]
        except KeyError:
            raise DFAEvaluationError(
                "no transition for state/symbol pair {!r}".format(key))
        self.symbols_consumed += 1
        return self.state

    @property
    def accepted(self) -> bool:
        return self.state in self.dfa.accepting_states


class TraceDFAMonitor:
    """Trace adapter enforcing a device prefix followed by one terminal symbol."""

    __slots__ = ("dfa", "monitor", "_finished", "_device_count")

    def __init__(self, dfa: DFA):
        dfa.validate_trace_alphabet()
        self.dfa = dfa
        self.monitor = DFAMonitor(dfa)
        self._finished = False
        self._device_count = 0

    def visit_device(self, device: int):
        if self._finished:
            raise DFAEvaluationError(
                "cannot consume a device symbol after trace finalization")
        if isinstance(device, bool) or not isinstance(device, int):
            raise DFAEvaluationError(
                "trace device symbols must be integer identifiers")
        self.monitor.consume(device)
        self._device_count += 1
        return self.monitor.state

    def finish(self, outcome: str) -> bool:
        if self._finished:
            raise DFAEvaluationError("trace monitor was already finalized")
        if self._device_count == 0:
            raise DFAEvaluationError("a trace must contain at least one device")
        if outcome not in TERMINAL_SYMBOLS:
            raise DFAEvaluationError(
                "unknown trace terminal outcome {!r}".format(outcome))
        self.monitor.consume(outcome)
        self._finished = True
        return self.monitor.accepted
