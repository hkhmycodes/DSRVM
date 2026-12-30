#!/usr/bin/env python3
"""Drive APKeep's interactive CLI on a pseudo-terminal and record each event.

APKeep's CLI uses JLine and expects a terminal. This runner creates a PTY,
loads the baseline forwarding table once, then invokes one update file per
primitive event and dumps the loop set after every event. It records both
APKeep's native internal measurements and outer command wall time.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import pty
import re
import select
import shlex
import subprocess
import time


PROMPT = b"APKeep>"


def _read_prompt(fd, process, timeout):
    chunks = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        ready, _, _ = select.select([fd], [], [], min(0.2, max(0.0, deadline - time.monotonic())))
        if not ready:
            if process.poll() is not None:
                raise RuntimeError(
                    f"APKeep exited with status {process.returncode} before returning prompt"
                )
            continue
        try:
            chunk = os.read(fd, 65536)
        except OSError:
            chunk = b""
        if not chunk:
            if process.poll() is not None:
                raise RuntimeError(
                    f"APKeep exited with status {process.returncode} before returning prompt"
                )
            continue
        chunks.append(chunk)
        joined = b"".join(chunks)
        if PROMPT in joined:
            return joined.decode("utf-8", errors="replace")
    raise TimeoutError("timed out waiting for APKeep prompt")


def _command(fd, process, command, timeout):
    start = time.perf_counter_ns()
    os.write(fd, (command + "\n").encode("utf-8"))
    output = _read_prompt(fd, process, timeout)
    elapsed_ms = (time.perf_counter_ns() - start) / 1e6
    return output, elapsed_ms


def _metric(output, label, cast=float):
    match = re.search(rf"(?m)^{re.escape(label)}:\s*([0-9]+(?:\.[0-9]+)?)", output)
    return cast(match.group(1)) if match else None


def _check_output(output, context):
    lowered = output.lower()
    if "exception" in lowered or "error:" in lowered or "elementnotfound" in lowered:
        raise RuntimeError(f"APKeep reported an error during {context}:\n{output[-4000:]}")


class ProcessSampler:
    def __init__(self, pid, interval=0.01):
        self.pid = pid
        self.interval = interval
        self.peak_kib = 0
        self.stop_event = __import__("threading").Event()
        self.thread = __import__("threading").Thread(target=self._run, daemon=True)

    def _sample(self):
        try:
            with open(f"/proc/{self.pid}/status", encoding="ascii") as stream:
                for line in stream:
                    if line.startswith("VmRSS:"):
                        self.peak_kib = max(self.peak_kib, int(line.split()[1]))
                        break
        except (OSError, ValueError, ProcessLookupError):
            pass

    def _run(self):
        while not self.stop_event.wait(self.interval):
            self._sample()
        self._sample()

    def start(self):
        self._sample()
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.thread.join()


def run(apkeep_jar, config_dir, output_dir, *, java="java",
        heap="4g", timeout=600):
    apkeep_jar = apkeep_jar.resolve()
    config_dir = config_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if not apkeep_jar.is_file():
        raise FileNotFoundError(apkeep_jar)
    if not (config_dir / "initial").is_file():
        raise FileNotFoundError(config_dir / "initial")
    (apkeep_jar.parent / "results").mkdir(parents=True, exist_ok=True)

    master, slave = pty.openpty()
    env = os.environ.copy()
    env.setdefault("TERM", "xterm")
    env["CLICOLOR"] = "0"
    process_start = time.perf_counter_ns()
    process = subprocess.Popen(
        [java, "-Xms256m", f"-Xmx{heap}", "-jar", str(apkeep_jar)],
        stdin=slave, stdout=slave, stderr=slave, cwd=apkeep_jar.parent,
        env=env, close_fds=True,
    )
    sampler = ProcessSampler(process.pid)
    sampler.start()
    os.close(slave)
    records = []
    full_log = []
    try:
        startup = _read_prompt(master, process, timeout)
        full_log.append(startup)

        init_cmd = f"init {shlex.quote(str(config_dir))}"
        init_output, init_wall = _command(master, process, init_cmd, timeout)
        _check_output(init_output, "init")
        full_log.append(init_output)

        initial_cmd = f"update {shlex.quote(str(config_dir / 'initial'))}"
        initial_output, initial_wall = _command(master, process, initial_cmd, timeout)
        _check_output(initial_output, "initial forwarding-table load")
        full_log.append(initial_output)
        init_loop_output, init_loop_wall = _command(master, process, "dump loops", timeout)
        full_log.append(init_loop_output)

        event_files = sorted(config_dir.glob("event-*"))
        for index, event_file in enumerate(event_files, 1):
            command = f"update {shlex.quote(str(event_file))}"
            event_output, event_wall = _command(master, process, command, timeout)
            _check_output(event_output, f"event {index}")
            full_log.append(event_output)

            loop_output, loop_wall = _command(master, process, "dump loops", timeout)
            full_log.append(loop_output)
            update_count = _metric(event_output, "Number of updates", int)
            if update_count != 1:
                raise RuntimeError(
                    f"APKeep did not acknowledge exactly one primitive update in {event_file.name}; "
                    f"reported count: {update_count}. See command output in the run log."
                )
            records.append({
                "event_index": index,
                "event_file": event_file.name,
                "outer_update_command_wall_ms": event_wall,
                "outer_dump_command_wall_ms": loop_wall,
                "apkeep_update_count": update_count,
                "apkeep_total_update_ms": _metric(event_output, "Total time", float),
                "apkeep_ppm_update_ms": _metric(event_output, "Update PPM time", float),
                "apkeep_loop_check_ms": _metric(event_output, "Check property time", float),
                "apkeep_loop_count": _metric(event_output, "Number of loops", int),
                "apkeep_gc_sampled_memory_mb": _metric(event_output, "Memory Usage", float),
                "loop_dump": loop_output,
                "reported_loop_marker_count": loop_output.count("loop found for"),
            })

        os.write(master, b"exit\n")
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            raise TimeoutError("APKeep did not exit after the exit command")
        # Drain the PTY after process termination without waiting for another prompt.
        while True:
            ready, _, _ = select.select([master], [], [], 0.1)
            if not ready:
                break
            try:
                tail = os.read(master, 65536)
            except OSError:
                break
            if not tail:
                break
            full_log.append(tail.decode("utf-8", errors="replace"))
    finally:
        sampler.stop()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        os.close(master)

    if process.returncode != 0:
        raise RuntimeError(f"APKeep exited with status {process.returncode}")
    log_path = output_dir / "apkeep.stdout.log"
    log_path.write_text("".join(full_log), encoding="utf-8")
    process_wall_ms = (time.perf_counter_ns() - process_start) / 1e6
    result = {
        "tool": "APKeep",
        "process_wall_time_ms": process_wall_ms,
        "peak_process_rss_kib_sampled": sampler.peak_kib,
        "measurement_note": (
            "APKeep internal PPM/check timers are native algorithm timings; outer wall time "
            "includes CLI/file-command overhead. Loop set is event-local and reflects "
            "APKeep's moved-AP checks, not a full-state rescan after unrelated updates."
        ),
        "initialization": {
            "init_command_wall_ms": init_wall,
            "initial_rule_load_wall_ms": initial_wall,
            "initial_loop_dump_wall_ms": init_loop_wall,
            "initial_loop_dump": init_loop_output,
        },
        "event_count": len(records),
        "events": records,
        "stdout_log": str(log_path),
        "return_code": process.returncode,
    }
    result_path = output_dir / "apkeep.results.json"
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--java", default="java")
    parser.add_argument("--heap", default="4g")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    result = run(args.jar, args.config, args.output, java=args.java,
                 heap=args.heap, timeout=args.timeout)
    print(json.dumps({
        "tool": result["tool"],
        "event_count": result["event_count"],
        "results": str(args.output / "apkeep.results.json"),
    }, indent=2))


if __name__ == "__main__":
    main()
