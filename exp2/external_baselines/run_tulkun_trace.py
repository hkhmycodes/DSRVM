#!/usr/bin/env python3
"""Run one Tulkun incremental simulation and preserve native/host measurements.

Tulkun's EventParser reports simulated distributed critical-path task timing.
The runner also records external process wall time and peak RSS. These metrics
must remain separately labeled; they are not interchangeable with DSRVM's
single-process update-to-verdict wall latency.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time


def _rss_kib(pid):
    try:
        with open(f"/proc/{pid}/status", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except (OSError, ValueError, ProcessLookupError):
        pass
    return 0


def _children(pid):
    try:
        with open(f"/proc/{pid}/task/{pid}/children", encoding="ascii") as stream:
            return [int(value) for value in stream.read().split()]
    except (OSError, ValueError, ProcessLookupError):
        return []


class TreeSampler:
    def __init__(self, pid, interval=0.01):
        self.pid = pid
        self.interval = interval
        self.peak_kib = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def _sample(self):
        total = _rss_kib(self.pid)
        for child in _children(self.pid):
            total += _rss_kib(child)
        self.peak_kib = max(self.peak_kib, total)

    def _loop(self):
        while not self._stop.wait(self.interval):
            self._sample()
        self._sample()

    def start(self):
        self._sample()
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join()


def run(jar, repo, network, output_dir, *, java="java", heap="4g",
        threads=1, timeout=1800, extra_args=()):
    jar = jar.resolve()
    repo = repo.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not jar.is_file():
        raise FileNotFoundError(jar)
    config = repo / "config" / network
    required = [
        config / "topology", config / "packet_space", config / "DPVNet.puml",
        config / "rule_incremental" / "incremental_sequence",
    ]
    missing = [str(path) for path in required if not path.is_file()]
    if missing:
        raise FileNotFoundError("missing Tulkun configuration files: " + ", ".join(missing))

    with (config / "rule_incremental" / "incremental_sequence").open(encoding="utf-8") as stream:
        event_count = sum(1 for line in stream if line.strip())

    command = [
        java, "-Xms256m", f"-Xmx{heap}", "-jar", str(jar),
        "is", network, "-t", str(event_count),
        "--show_result", "--show_time_list", "--thread_pool_size", str(threads),
        *extra_args,
    ]
    env = os.environ.copy()
    env.pop("CLASSPATH", None)
    start = time.perf_counter_ns()
    process = subprocess.Popen(
        command, cwd=repo, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
    )
    sampler = TreeSampler(process.pid)
    sampler.start()
    try:
        stdout, _ = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, _ = process.communicate()
        raise TimeoutError(f"Tulkun timed out after {timeout}s; partial output:\n{stdout[-4000:]}")
    finally:
        sampler.stop()
    wall_ms = (time.perf_counter_ns() - start) / 1e6

    (output_dir / "tulkun.stdout.log").write_text(stdout, encoding="utf-8")
    if process.returncode != 0:
        raise RuntimeError(
            f"Tulkun exited with status {process.returncode}; see "
            f"{output_dir / 'tulkun.stdout.log'}\n{stdout[-5000:]}"
        )

    native_time_matches = re.findall(
        r"verification time:\s*\[(.*?)\]", stdout, flags=re.DOTALL
    )
    native_times_raw = native_time_matches[-1].replace("\n", " ").strip() if native_time_matches else None
    native_values = []
    if native_times_raw:
        for token in native_times_raw.split(","):
            token = token.strip()
            try:
                native_values.append(float(token))
            except ValueError:
                continue

    invariant_rows = []
    for line in stdout.splitlines():
        if "invariants:" not in line or "result:" not in line:
            continue
        match = re.search(r"invariants:\s*\((.*?),\s*(.*?)\)\s*,\s*result:\s*(true|false)",
                          line, flags=re.IGNORECASE)
        if match:
            invariant_rows.append({
                "match": match.group(1).strip(),
                "path": match.group(2).strip(),
                "result": match.group(3).lower() == "true",
            })

    result = {
        "tool": "Tulkun",
        "command": command,
        "event_count": event_count,
        "wall_time_ms": wall_ms,
        "peak_process_tree_rss_kib_sampled": sampler.peak_kib,
        "native_verification_times_raw": native_times_raw,
        "native_verification_times_ms": native_values,
        "native_verification_time_semantics": (
            "Tulkun EventParser task critical-path time in its simulated distributed execution; "
            "not host wall time and not directly comparable to DSRVM wall latency."
        ),
        "invariant_result_updates": invariant_rows,
        "stdout_log": str(output_dir / "tulkun.stdout.log"),
        "return_code": process.returncode,
    }
    (output_dir / "tulkun.results.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--network", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--java", default="java")
    parser.add_argument("--heap", default="4g")
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    result = run(args.jar, args.repo, args.network, args.output,
                 java=args.java, heap=args.heap, threads=args.threads,
                 timeout=args.timeout)
    print(json.dumps({
        "tool": result["tool"],
        "events": result["event_count"],
        "wall_time_ms": result["wall_time_ms"],
        "peak_process_tree_rss_kib_sampled": result["peak_process_tree_rss_kib_sampled"],
        "results": str(args.output / "tulkun.results.json"),
    }, indent=2))


if __name__ == "__main__":
    main()
