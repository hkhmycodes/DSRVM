#!/usr/bin/env python3
"""RQ2 execution engine: device decomposition, parallel workers, and incremental orchestration."""

from __future__ import annotations

from bisect import bisect_right
from concurrent.futures import ProcessPoolExecutor
import hashlib
import multiprocessing
import json
import os
from pathlib import Path
import platform
import resource
import statistics
import sys
import threading
import time
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_EXP1_CANDIDATES = (
    _PROJECT_ROOT / "exp1",
    _PROJECT_ROOT / "Exp1" / "exp1_bundle" / "exp1",
)
for _exp1_path in _EXP1_CANDIDATES:
    if (_exp1_path / "common.py").is_file():
        sys.path.insert(0, str(_exp1_path))
        break
else:
    raise ImportError(
        "Could not locate Exp1 modules. Expected exp1/ or "
        "Exp1/exp1_bundle/exp1/ beside exp2/."
    )

from benchmark import prepare as prepare_flat_workload
from incremental import CumulativeModel, predecessor_set
from fec import BitSlicedFECModel
from fec_cached_successors import BitSlicedFECModel as CachedSuccessorFECModel

_FEC_MODELS = (BitSlicedFECModel, CachedSuccessorFECModel)


_NATIVE_BIT_COUNT = getattr(int, "bit_count", None)
if _NATIVE_BIT_COUNT is not None:
    def _bit_count(value):
        """Use CPython's native population count when available."""
        return _NATIVE_BIT_COUNT(value)
else:
    def _bit_count(value):
        """Portable population count for Python versions before 3.10."""
        return bin(value).count("1")


def _rank(values, percentile):
    values = sorted(values)
    if not values:
        return None
    index = max(0, min(len(values) - 1, (percentile * len(values) + 99) // 100 - 1))
    return values[index]


def summarize(values):
    values = list(values)
    if not values:
        return {"count": 0, "median": None, "p95": None, "p99": None}
    return {
        "count": len(values),
        "median": statistics.median(values),
        "p95": _rank(values, 95),
        "p99": _rank(values, 99),
        "min": min(values),
        "max": max(values),
    }


def _read_rss_kib(pid):
    try:
        with open(f"/proc/{pid}/statm", "r", encoding="ascii") as stream:
            resident_pages = int(stream.read().split()[1])
        page_size = os.sysconf("SC_PAGE_SIZE")
        return resident_pages * page_size // 1024
    except (OSError, ValueError, IndexError, ProcessLookupError):
        return 0


class ProcessTreeMemorySampler:
    """Sample parent + worker RSS so parallel memory is not silently omitted."""

    def __init__(self, interval_seconds=0.01):
        self.interval_seconds = interval_seconds
        self.parent_peak_kib = 0
        self.tree_peak_kib = 0
        self.worker_peak_kib = 0
        self._stop = threading.Event()
        self._thread = None

    def _sample(self):
        parent = os.getpid()
        parent_rss = _read_rss_kib(parent)
        children = set()
        try:
            with open(f"/proc/{parent}/task/{parent}/children", "r", encoding="ascii") as stream:
                children.update(int(value) for value in stream.read().split())
        except OSError:
            pass
        worker_rss = sum(_read_rss_kib(pid) for pid in children)
        self.parent_peak_kib = max(self.parent_peak_kib, parent_rss)
        self.worker_peak_kib = max(self.worker_peak_kib, worker_rss)
        self.tree_peak_kib = max(self.tree_peak_kib, parent_rss + worker_rss)

    def _run(self):
        while not self._stop.is_set():
            self._sample()
            self._stop.wait(self.interval_seconds)
        self._sample()

    def start(self):
        self._sample()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join()


def _ping_worker(value):
    return value


def load_workload(path):
    raw_bytes = Path(path).read_bytes()
    raw = json.loads(raw_bytes)
    batches_raw = raw.get("event_batches")
    if not isinstance(batches_raw, list) or not batches_raw:
        raise ValueError("workload must contain a nonempty event_batches list")
    flattened = []
    batch_lengths = []
    for batch in batches_raw:
        updates = batch.get("updates")
        if not isinstance(updates, list) or not updates:
            raise ValueError(f"event batch {batch.get('id')} has no updates")
        flattened.extend(updates)
        batch_lengths.append(len(updates))
    # The existing parser performs strict rule, port, prefix, and update validation.
    flat = dict(raw)
    flat["updates"] = flattened
    names, port_names, links, initial, parsed = prepare_flat_workload(flat)
    grouped = []
    position = 0
    for count in batch_lengths:
        grouped.append(parsed[position:position + count])
        position += count
    if position != len(parsed):
        raise AssertionError("batch parser did not consume every update")
    if not parsed:
        raise ValueError("no parsed updates")
    return {
        "raw": raw,
        "raw_bytes": raw_bytes,
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "names": names,
        "port_names": port_names,
        "links": links,
        "initial": initial,
        "batches": grouped,
        "batch_meta": [{"id": b.get("id", f"batch-{i+1}"),
                        "kind": b.get("kind", "update"),
                        "update_count": len(b["updates"])}
                       for i, b in enumerate(batches_raw)],
    }


def independent_graph_verdict(boundaries, classes, names, endpoint_names, track):
    """Independent graph walk; does not call PacketClass/SourcePacketClass code."""
    sink = len(names)
    endpoint_ids = {names.index(name) for name in endpoint_names}
    ranges = []
    previous = None
    for class_index, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
        if hasattr(classes, "actions_at"):
            actions = classes.actions_at(class_index)
        else:
            actions = classes[class_index].actions
        observations = []
        sources = range(len(names)) if track == "loop" else sorted(endpoint_ids)
        for source in sources:
            current = source
            visited = []
            seen = set()
            while current != sink and current not in seen:
                seen.add(current)
                visited.append(current)
                current = actions[current][0]
            if track == "loop":
                if current in seen:
                    observations.append(names[source])
            else:
                for destination in visited:
                    if destination in endpoint_ids and destination != source:
                        observations.append([names[source], names[destination]])
        if track == "loop":
            observations.sort()
        else:
            observations.sort()
        frozen = tuple(tuple(item) if isinstance(item, list) else item
                       for item in observations)
        if frozen == previous:
            ranges[-1]["end_exclusive"] = end
        else:
            formatted = (list(observations) if track == "loop" else observations)
            ranges.append({"start": start, "end_exclusive": end,
                           "observations": formatted})
            previous = frozen
    return ranges


def project_endpoint_reach(full_verdict, endpoint_names):
    """Filter cached all-device path observations to edge-switch pairs."""
    endpoints = set(endpoint_names)
    projected = []
    previous = None
    for row in full_verdict:
        observations = sorted([pair for pair in row["observations"]
                               if pair[0] in endpoints and pair[1] in endpoints])
        frozen = tuple(tuple(pair) for pair in observations)
        if frozen == previous:
            projected[-1]["end_exclusive"] = row["end_exclusive"]
        else:
            projected.append({"start": row["start"],
                              "end_exclusive": row["end_exclusive"],
                              "observations": [list(pair) for pair in observations]})
            previous = frozen
    return projected


def _compare_verdict(actual, expected, label):
    if actual != expected:
        for index, (left, right) in enumerate(zip(actual, expected)):
            if left != right:
                raise AssertionError(
                    f"semantic mismatch at {label}, interval {index}:\n"
                    f"actual={left}\nexpected={right}")
        raise AssertionError(
            f"semantic mismatch at {label}: range count actual={len(actual)}, "
            f"expected={len(expected)}")



def _predecessor_masks(actions, device_count):
    predecessors = [0] * (device_count + 1)
    for source, (target, _) in enumerate(actions):
        predecessors[target] |= 1 << source
    return predecessors


def _state_change_audit(old_boundaries, old_actions, new_model, names):
    """Independent update-impact audit, outside the timed measurement window."""
    if old_boundaries is None or old_actions is None:
        return {"changed_interval_count": 0, "changed_device_count": 0,
                "safe_source_count": 0, "safe_source_class_pairs": 0,
                "safe_source_fraction": 0.0, "max_safe_sources_per_interval": 0}
    changed_intervals = 0
    changed_devices = set()
    safe_union = set()
    safe_pairs = 0
    max_safe = 0
    n = len(names)
    for new_index, address in enumerate(new_model.boundaries[:-1]):
        old_index = bisect_right(old_boundaries, address) - 1
        if old_index < 0 or old_index >= len(old_actions):
            raise AssertionError(f"new interval {address} is outside the previous partition")
        previous = old_actions[old_index]
        current = new_model.classes[new_index].actions
        changed = 0
        local_changed = []
        for device, (old_action, new_action) in enumerate(zip(previous, current)):
            # Reachability/loop semantics depend on the next hop, not the local port label.
            if old_action[0] != new_action[0]:
                changed |= 1 << device
                local_changed.append(names[device])
        if not changed:
            continue
        changed_intervals += 1
        changed_devices.update(local_changed)
        old_pred = _predecessor_masks(previous, n)
        new_pred = _predecessor_masks(current, n)
        safe = predecessor_set(new_pred, changed, old_pred)
        safe_count = _bit_count(safe)
        safe_pairs += safe_count
        max_safe = max(max_safe, safe_count)
        safe_union.update(names[device] for device in range(n) if safe & (1 << device))
    denominator = changed_intervals * n
    return {
        "changed_interval_count": changed_intervals,
        "changed_device_count": len(changed_devices),
        "safe_source_count": len(safe_union),
        "safe_source_class_pairs": safe_pairs,
        "safe_source_fraction": safe_pairs / denominator if denominator else 0.0,
        "max_safe_sources_per_interval": max_safe,
    }

def _apply_batch_to_rules(rules, batch):
    for operation, rule_id, replacement in batch:
        if operation == "remove":
            if rule_id not in rules:
                raise ValueError(f"rebuild cannot remove missing rule {rule_id}")
            del rules[rule_id]
        elif operation in ("add", "replace"):
            if operation == "add" and rule_id in rules:
                raise ValueError(f"rebuild cannot add existing rule {rule_id}")
            if operation == "replace" and rule_id not in rules:
                raise ValueError(f"rebuild cannot replace missing rule {rule_id}")
            rules[rule_id] = replacement
        else:
            raise ValueError(f"unknown update operation {operation}")


def _one_run(prepared, track, engine, executor=None, fec_min_saving=0.20,
             audit_metrics=True):
    names = prepared["names"]
    links = prepared["links"]
    endpoints = prepared["raw"]["destination_edges"]
    rules = prepared["initial"].copy()
    model = None
    rows = []

    snapshots = [(None, None)] + list(zip(prepared["batch_meta"], prepared["batches"]))
    for snapshot_index, (meta, batch) in enumerate(snapshots):
        label = "initial" if meta is None else meta["id"]
        # Diagnostic snapshots are prepared before the timed interval.  The
        # matched baseline matrix can disable them entirely to avoid charging
        # full-state audit copies to the non-FEC engines or inflating their RSS.
        if audit_metrics:
            old_boundaries = model.boundaries.copy() if model is not None else None
            old_actions = (
                [packet_class.actions for packet_class in model.classes]
                if model is not None and hasattr(model, "classes") else None
            )
        else:
            old_boundaries = None
            old_actions = None
        delivered = perf_counter_ns()
        maintenance_start = delivered

        if engine == "rebuild":
            if batch is not None:
                _apply_batch_to_rules(rules, batch)
            model = CumulativeModel(names, links, rules, selective=False, executor=executor)
        elif engine in ("incremental-interval", "incremental-safe-set"):
            selective = engine == "incremental-safe-set"
            if model is None:
                model = CumulativeModel(names, links, rules,
                                        selective=selective, executor=executor)
            elif batch is not None:
                model.apply_batch(batch, audit=False, executor=executor)
        elif engine in ("incremental-fec", "incremental-fec-cached"):
            if model is None:
                if engine == "incremental-fec-cached":
                    model = CachedSuccessorFECModel(names, links, rules, endpoints)
                else:
                    model = BitSlicedFECModel(
                        names, links, rules, endpoints,
                        fec_min_saving=fec_min_saving,
                    )
            elif batch is not None:
                model.apply_batch(batch, collect_audit=audit_metrics)
        else:
            raise ValueError(f"unknown engine: {engine}")

        maintenance_done = perf_counter_ns()
        # The FEC model is deliberately serial and exposes verdict(track) without
        # the ProcessPoolExecutor parameter used by the other engines.
        raw_verdict = (
            model.verdict(track)
            if engine in ("incremental-fec", "incremental-fec-cached")
            else model.verdict(track, executor=executor)
        )
        if track == "reach":
            actual = project_endpoint_reach(raw_verdict, endpoints)
        else:
            actual = raw_verdict
        verdict_done = perf_counter_ns()

        # The independent walk is deliberately outside the timed interval.
        expected = independent_graph_verdict(
            model.boundaries,
            model if isinstance(model, _FEC_MODELS) else model.classes,
            names, endpoints, track)
        _compare_verdict(actual, expected, f"{engine}/{track}/{label}")

        action_updates = len(batch) if batch is not None else 0
        if audit_metrics:
            impact = (
                model.finalize_update_audit() if isinstance(model, _FEC_MODELS)
                else _state_change_audit(old_boundaries, old_actions, model, names)
            )
        else:
            if isinstance(model, _FEC_MODELS):
                model.discard_update_audit()
            impact = {
                "changed_interval_count": None,
                "changed_device_count": None,
                "safe_source_count": None,
                "safe_source_class_pairs": None,
                "safe_source_fraction": None,
                "max_safe_sources_per_interval": None,
            }
        row = {
            "snapshot": snapshot_index,
            "event": label,
            "event_kind": "initial" if meta is None else meta["kind"],
            "update_count": action_updates,
            "rule_count": len(model.rules),
            "packet_classes": (model.classes_count if isinstance(model, _FEC_MODELS)
                               else len(model.classes)),
            **impact,
            "maintenance_ms": (maintenance_done - maintenance_start) / 1e6,
            "verification_ms": (verdict_done - maintenance_done) / 1e6,
            "update_to_verdict_ms": ((verdict_done - delivered) / 1e6
                                     if snapshot_index else None),
            "verdict": actual,
        }
        if isinstance(model, _FEC_MODELS):
            statistics_row = model.fec_statistics()
            statistics_row.setdefault("fec_packed_mask_count", statistics_row["fec_group_count"])
            statistics_row.setdefault(
                "fec_min_saving",
                model.fec_min_saving if isinstance(model, BitSlicedFECModel) else None,
            )
            row.update(statistics_row)
        rows.append(row)
    return rows


def _summary_for_engine(
    prepared, track, engine, workers, warmups, repeats, fec_min_saving=None,
    audit_metrics=True,
):
    if workers < 1:
        raise ValueError("workers must be >= 1")
    executor = None
    pool_init_ms = 0.0
    if workers > 1:
        pool_start = perf_counter_ns()
        executor = ProcessPoolExecutor(
            max_workers=workers, mp_context=multiprocessing.get_context("spawn"))
        executor.submit(_ping_worker, "ready").result()
        pool_init_ms = (perf_counter_ns() - pool_start) / 1e6

    sampler = ProcessTreeMemorySampler()
    sampler.start()
    try:
        for _ in range(warmups):
            _one_run(
                prepared, track, engine, executor=executor,
                fec_min_saving=(0.20 if fec_min_saving is None else fec_min_saving),
                audit_metrics=audit_metrics,
            )
        timing_runs = []
        canonical_verdicts = None
        for _ in range(repeats):
            run = _one_run(
                prepared, track, engine, executor=executor,
                fec_min_saving=(0.20 if fec_min_saving is None else fec_min_saving),
                audit_metrics=audit_metrics,
            )
            current_verdicts = [row.pop("verdict") for row in run]
            if canonical_verdicts is None:
                canonical_verdicts = current_verdicts
            elif current_verdicts != canonical_verdicts:
                raise AssertionError(f"non-deterministic verdict across repeats: {engine}/{track}")
            timing_runs.append(run)
    finally:
        sampler.stop()
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)

    update_samples = [row["update_to_verdict_ms"]
                      for run in timing_runs for row in run[1:]]
    maintenance_samples = [row["maintenance_ms"]
                           for run in timing_runs for row in run[1:]]
    verification_samples = [row["verification_ms"]
                            for run in timing_runs for row in run[1:]]
    initial_build = [run[0]["maintenance_ms"] for run in timing_runs]
    initial_verify = [run[0]["verification_ms"] for run in timing_runs]
    all_rows = [row for run in timing_runs for row in run]

    return {
        "engine": engine,
        "track": track,
        "fec_min_saving": fec_min_saving,
        "workers": workers,
        "parallel_backend": "ProcessPoolExecutor" if workers > 1 else "serial",
        "worker_pool_startup_ms": pool_init_ms,
        "warmups": warmups,
        "repeats": repeats,
        "initial_construction_ms": summarize(initial_build),
        "initial_verification_ms": summarize(initial_verify),
        "update_maintenance_ms": summarize(maintenance_samples),
        "update_verification_ms": summarize(verification_samples),
        "update_to_verdict_ms": summarize(update_samples),
        "peak_parent_rss_kib_sampled": sampler.parent_peak_kib,
        "peak_worker_rss_kib_sampled": sampler.worker_peak_kib,
        "peak_process_tree_rss_kib_sampled": sampler.tree_peak_kib,
        "runs": timing_runs,
        "verdicts": canonical_verdicts,
        "per_snapshot_counts": [
            {key: row[key] for key in (
                "snapshot", "event", "event_kind", "update_count",
                "rule_count", "packet_classes", "changed_interval_count",
                "changed_device_count", "safe_source_count",
                "safe_source_class_pairs", "safe_source_fraction",
                "max_safe_sources_per_interval"
            )}
            for row in all_rows[:len(timing_runs[0])]
        ] if timing_runs else [],
        "fec_statistics_by_snapshot": [
            {key: row[key] for key in (
                "fec_group_count", "fec_membership_count",
                "mean_memberships_per_fec", "fec_sparse_mask_count",
                "fec_dense_mask_count", "fec_packed_mask_count", "fec_mask_payload_bytes",
                "fec_mask_wrapper_bytes", "fec_fallback_device_count",
                "fec_fallback_class_assignments", "fec_fallback_bytes",
                "fec_successor_index_bytes", "fec_structure_bytes", "fec_min_saving"
            )}
            for row in timing_runs[0]
        ] if timing_runs and engine in ("incremental-fec", "incremental-fec-cached") else [],
    }


def run_experiment(
    workload_path, *, engines, tracks, worker_counts,
    warmups=1, repeats=5, fec_min_savings=(0.0, 0.10, 0.20, 0.30, 0.40, 0.50),
    audit_metrics=True,
):
    prepared = load_workload(workload_path)
    metadata = prepared["raw"].get("metadata", {})
    thresholds = sorted(set(float(value) for value in fec_min_savings))
    if not thresholds or any(value < 0.0 or value > 1.0 for value in thresholds):
        raise ValueError("fec_min_savings must contain values between 0.0 and 1.0")
    results = []
    for track in tracks:
        for engine in engines:
            # The FEC engine is serial; repeat it for every policy threshold so
            # representation choice is measured on the exact same workload.
            is_fec_engine = engine in ("incremental-fec", "incremental-fec-cached")
            selected_workers = [1] if is_fec_engine else worker_counts
            policies = thresholds if engine == "incremental-fec" else [None]
            for workers in selected_workers:
                for threshold in policies:
                    result = _summary_for_engine(
                        prepared, track, engine, workers, warmups, repeats,
                        fec_min_saving=threshold,
                        audit_metrics=audit_metrics,
                    )
                    results.append(result)
    return {
        "experiment": "DSRVM-RQ2-fat-tree-orchestrated",
        "workload": str(Path(workload_path).name),
        "workload_sha256": prepared["sha256"],
        "topology": metadata,
        "host": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "machine": platform.machine(),
            "logical_cpus": os.cpu_count(),
        },
        "method": {
            "engines": engines,
            "tracks": tracks,
            "worker_counts": worker_counts,
            "fec_min_savings": thresholds,
            "parallelism": "device-local prefix-table workers + packet-class graph/cache workers; coordinator merges slices and commits one verdict per atomic batch",
            "timing_boundary": "update delivered to post-batch verdict; pool startup reported separately; input parsing excluded",
            "memory_boundary": "sampled parent plus live process-pool children; sampling interval 10 ms",
            "independent_validation": "post-timing graph walk over every packet-class transition and every measured source",
            "diagnostic_audit_metrics": "enabled" if audit_metrics else "disabled; full-state audit snapshots excluded from timing and RSS",
        },
        "results": results,
    }
