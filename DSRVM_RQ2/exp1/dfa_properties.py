"""DFA instances equivalent to the legacy RQ1 trace predicates."""
from typing import Callable, Iterable, Sequence, Tuple

from dfa import DFA, TERMINAL_SYMBOLS


def _device_alphabet(device_ids: Iterable[int]) -> Tuple[int, ...]:
    devices = tuple(device_ids)
    if not devices:
        raise ValueError("at least one device ID (including the sink) is required")
    if len(set(devices)) != len(devices):
        raise ValueError("device IDs must be unique")
    if any(isinstance(v, bool) or not isinstance(v, int) for v in devices):
        raise ValueError("device IDs must be integers")
    return devices


def _make_dfa(name: str, device_ids: Sequence[int], states: Sequence[str],
              start: str, accepting: Sequence[str],
              transition: Callable[[str, object], str]) -> DFA:
    alphabet = tuple(device_ids) + tuple(sorted(TERMINAL_SYMBOLS))
    rows = []
    for state in states:
        for symbol in alphabet:
            rows.append((state, symbol, transition(state, symbol)))
    return DFA.from_rows(
        name=name,
        states=states,
        alphabet=alphabet,
        start_state=start,
        accepting_states=accepting,
        transition_rows=rows,
    )


def dfa_reach(device_ids: Iterable[int]) -> DFA:
    devices = _device_alphabet(device_ids)
    states = ("scan", "accept", "reject")

    def step(state, symbol):
        if state == "reject":
            return "reject"
        if state == "accept":
            return "reject"
        if symbol in devices:
            return "scan"
        return "accept" if symbol == "reach" else "reject"

    return _make_dfa("reach", devices, states, "scan", ("accept",), step)


def dfa_reach_avoid(device_ids: Iterable[int], forbidden_dev: int) -> DFA:
    devices = _device_alphabet(device_ids)
    if forbidden_dev not in devices:
        raise ValueError("forbidden device is not in the declared trace alphabet")
    states = ("scan", "seen_forbidden", "accept", "reject")

    def step(state, symbol):
        if state in ("accept", "reject"):
            return "reject" if state == "accept" else "reject"
        if symbol in devices:
            if state == "seen_forbidden" or symbol == forbidden_dev:
                return "seen_forbidden"
            return "scan"
        if symbol == "reach" and state == "scan":
            return "accept"
        return "reject"

    return _make_dfa(
        "reach_avoid({})".format(forbidden_dev), devices, states, "scan",
        ("accept",), step)


def dfa_loop_free(device_ids: Iterable[int]) -> DFA:
    devices = _device_alphabet(device_ids)
    states = ("scan", "accept", "reject")

    def step(state, symbol):
        if state == "reject":
            return "reject"
        if state == "accept":
            return "reject"
        if symbol in devices:
            return "scan"
        return "accept" if symbol in ("reach", "drop") else "reject"

    return _make_dfa("loop_free", devices, states, "scan", ("accept",), step)


def dfa_blackhole_free(device_ids: Iterable[int]) -> DFA:
    devices = _device_alphabet(device_ids)
    states = ("scan", "accept", "reject")

    def step(state, symbol):
        if state == "reject":
            return "reject"
        if state == "accept":
            return "reject"
        if symbol in devices:
            return "scan"
        return "accept" if symbol in ("reach", "loop") else "reject"

    return _make_dfa(
        "blackhole_free", devices, states, "scan", ("accept",), step)


def dfa_any(device_ids: Iterable[int]) -> DFA:
    devices = _device_alphabet(device_ids)
    states = ("accept",)

    def step(state, symbol):
        return "accept"

    return _make_dfa("any", devices, states, "accept", ("accept",), step)
