#!/usr/bin/env python3
"""Run reproducible DSRVM comparisons against pinned APKeep, Flash, and Tulkun."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
EXP2 = HERE.parent
sys.path.insert(0, str(EXP2))

from fat_tree import workload as make_workload
from exporters import (
    apkeep_workload, export_apkeep, export_flash, export_tulkun,
    generate_tulkun_dpvnet, per_rule_workload,
)


def percentile(values: list[float], pct: int) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, (pct * len(ordered) + 99) // 100 - 1))
    return float(ordered[index])


def summarize(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "median": None, "p95": None, "p99": None}
    return {
        "count": len(values), "median": float(statistics.median(values)),
        "p95": percentile(values, 95), "p99": percentile(values, 99),
        "min": float(min(values)), "max": float(max(values)),
    }


def process_tree_rss_kib(root_pid: int) -> int:
    """Best-effort process-tree RSS sum for Linux."""
    todo, seen, total = [root_pid], set(), 0
    page_kib = os.sysconf("SC_PAGE_SIZE") / 1024
    while todo:
        pid = todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            with open(f"/proc/{pid}/statm", "r", encoding="ascii") as stream:
                total += int(stream.read().split()[1]) * page_kib
            with open(f"/proc/{pid}/task/{pid}/children", "r", encoding="ascii") as stream:
                todo.extend(int(token) for token in stream.read().split())
        except (OSError, ValueError, IndexError, ProcessLookupError):
            pass
    return int(total)


def run_process(command: list[str], *, cwd: Path, env: dict[str, str],
                input_text: str | None = None, timeout: int = 3600) -> dict[str, Any]:
    started = time.perf_counter()
    proc = subprocess.Popen(
        command, cwd=str(cwd), env=env,
        stdin=subprocess.PIPE if input_text is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    peak = 0
    stop = threading.Event()

    def sampler():
        nonlocal peak
        while not stop.is_set():
            peak = max(peak, process_tree_rss_kib(proc.pid))
            stop.wait(0.01)
        peak = max(peak, process_tree_rss_kib(proc.pid))

    thread = threading.Thread(target=sampler, daemon=True)
    thread.start()
    try:
        stdout, stderr = proc.communicate(input=input_text, timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
        raise RuntimeError(
            f"Command timed out after {timeout}s: {shlex.join(command)}\n"
            f"stdout:\n{stdout[-3000:]}\nstderr:\n{stderr[-3000:]}"
        )
    finally:
        stop.set()
        thread.join()
    return {
        "returncode": proc.returncode, "stdout": stdout, "stderr": stderr,
        "wall_seconds": time.perf_counter() - started,
        "peak_rss_kib_sampled": peak, "command": command,
    }


def clean_env(java_home: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "LC_ALL": "C", "LANG": "C", "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
        "NUMEXPR_NUM_THREADS": "1", "TERM": "xterm",
    })
    if java_home is not None:
        java = java_home / "bin" / "java"
        if not java.is_file():
            raise FileNotFoundError(f"Java executable missing: {java}")
        env["JAVA_HOME"] = str(java_home)
        env["PATH"] = str(java_home / "bin") + os.pathsep + env.get("PATH", "")
    return env


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

EXPECTED_BASELINE_REVISIONS = {
    "apkeep": "7b71bff46f247ca623d39ccab65c03c0ec01cb6b",
    "flash": "b22993080047daaa3ab8cf8b21ad665b5a10dc86",
    "tulkun": "e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326",
}


def git_revision(path: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def run_dsrvm(workload_path: Path, *, k: int, seed: int, batch_size: int,
              track: str, warmups: int, repeats: int, out_dir: Path,
              fec_min_saving: float, timeout: int) -> dict[str, Any]:
    """Run the repository's actual harness on a protocol-specific workload."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dsrvm_python = Path(os.environ.get("PYTHON_DSRVM", sys.executable))
    if not dsrvm_python.is_file():
        raise FileNotFoundError(f"DSRVM Python interpreter not found: {dsrvm_python}")
    command = [
        str(dsrvm_python), str(EXP2 / "run_rq2.py"),
        "--k", str(k), "--seed", str(seed), "--batch-size", str(batch_size),
        "--workers", "1",
        "--engines", "incremental-safe-set", "incremental-fec",
        "--tracks", track,
        "--warmups", str(warmups), "--repeats", str(repeats),
        "--fec-min-savings", str(fec_min_saving),
        "--workload-json", str(workload_path.resolve()),
        "--out-dir", str(out_dir.resolve()), "--no-audit-metrics",
    ]
    result = run_process(command, cwd=EXP2, env=clean_env(), timeout=timeout)
    (out_dir / "runner.stdout.log").write_text(result["stdout"], encoding="utf-8")
    (out_dir / "runner.stderr.log").write_text(result["stderr"], encoding="utf-8")
    if result["returncode"] != 0:
        raise RuntimeError(
            f"DSRVM {track} run failed. Inspect {out_dir}/runner.stderr.log\n"
            f"{result['stdout'][-2500:]}\n{result['stderr'][-2500:]}"
        )
    result_path = out_dir / f"fat-tree-k{k}-b{batch_size}-s{seed}.results.json"
    if not result_path.is_file():
        raise FileNotFoundError(f"Expected DSRVM result missing: {result_path}")
    data = json.loads(result_path.read_text(encoding="utf-8"))
    data["_result_path"] = str(result_path)
    return data


def get_dsrvm_result(data: dict[str, Any], engine: str, track: str) -> dict[str, Any]:
    found = [x for x in data["results"]
             if x.get("engine") == engine and x.get("track") == track]
    if len(found) != 1:
        raise ValueError(f"Expected one DSRVM row for {engine}/{track}, got {len(found)}")
    return found[0]


def dsrvm_loop_bools(verdicts: list[Any]) -> list[bool]:
    return [any(bool(row.get("observations")) for row in snap) for snap in verdicts]


def dsrvm_final_reach(verdicts: list[Any], endpoints: list[str]) -> dict[str, bool]:
    if not verdicts:
        raise ValueError("DSRVM has no reachability snapshots")
    ranges = verdicts[-1]
    output = {}
    for dst_index, dst in enumerate(endpoints):
        second, third = divmod(dst_index, 256)
        address = (10 << 24) | (second << 16) | (third << 8)
        rows = [r for r in ranges
                if int(r["start"]) <= address < int(r["end_exclusive"])]
        if len(rows) != 1:
            raise ValueError(f"Expected one final DSRVM interval for endpoint {dst}, got {len(rows)}")
        observed = {tuple(pair) for pair in rows[0]["observations"]}
        for src in endpoints:
            if src != dst:
                output[f"{src}->{dst}"] = (src, dst) in observed
    return output


def compile_flash_adapter(jar: Path, output_dir: Path, java_home: Path) -> Path:
    source = HERE / "FlashLoopAdapter.java"
    javac = java_home / "bin" / "javac"
    if not jar.is_file():
        raise FileNotFoundError(f"Flash assembly JAR not found: {jar}")
    if not javac.is_file():
        raise FileNotFoundError(f"javac not found: {javac}")
    classes = output_dir / "classes"
    classes.mkdir(parents=True, exist_ok=True)
    marker = classes / "org" / "dsrvm" / "external" / "FlashLoopAdapter.class"
    if marker.exists() and marker.stat().st_mtime >= source.stat().st_mtime:
        return classes
    result = run_process(
        [str(javac), "-encoding", "UTF-8", "-cp", str(jar.resolve()),
         "-d", str(classes.resolve()), str(source.resolve())],
        cwd=EXP2, env=clean_env(java_home), timeout=300,
    )
    if result["returncode"] != 0 or not marker.exists():
        raise RuntimeError("Flash adapter compilation failed:\n"
                           + result["stdout"][-3000:] + result["stderr"][-5000:])
    return classes


def parse_flash(stdout: str) -> tuple[dict[str, float], list[dict[str, Any]]]:
    build = re.search(r"BUILD build_ms=([0-9.]+) verify_ms=([0-9.]+)", stdout)
    if not build:
        raise ValueError("Flash adapter output lacks BUILD metrics")
    pattern = re.compile(
        r"SNAP index=(\d+) event=(\S+) maintenance_ms=([0-9.]+) "
        r"early_detect_ms=([0-9.]+) early_found=([01]) "
        r"full_verify_ms=([0-9.]+) loop=([01])"
    )
    snaps = []
    for m in pattern.finditer(stdout):
        snaps.append({
            "index": int(m.group(1)), "event": m.group(2),
            "maintenance_ms": float(m.group(3)),
            "early_detect_ms": float(m.group(4)),
            "early_loop_detected": bool(int(m.group(5))),
            "full_snapshot_verify_ms": float(m.group(6)),
            "update_to_detection_ms": float(m.group(3)) + float(m.group(4)),
            "loop": bool(int(m.group(7))),
        })
    if not snaps:
        raise ValueError("Flash adapter emitted no SNAP metrics")
    return {"build_ms": float(build.group(1)), "verify_ms": float(build.group(2))}, snaps


def run_flash(workload: dict[str, Any], *, out_dir: Path, warmups: int,
              repeats: int, heap: str, timeout: int) -> dict[str, Any]:
    vendor = EXP2 / "vendor" / "flash"
    jar = vendor / "flash.jar"
    java_home = Path(os.environ.get(
        "JAVA_HOME_FLASH", "/usr/lib/jvm/java-17-openjdk-amd64"))
    classes = compile_flash_adapter(jar, out_dir / "adapter", java_home)
    workload_file = out_dir / "flash-workload.txt"
    export_flash(workload, workload_file)
    env = clean_env(java_home)
    java_opts = shlex.split(os.environ.get("FLASH_JAVA_OPTS", f"-Xms256m -Xmx{heap}"))
    command = [
        str(java_home / "bin" / "java"), *java_opts, "-cp",
        os.pathsep.join([str(classes.resolve()), str(jar.resolve())]),
        "org.dsrvm.external.FlashLoopAdapter", str(workload_file.resolve()),
    ]
    for i in range(warmups):
        result = run_process(command, cwd=vendor, env=env, timeout=timeout)
        if result["returncode"] != 0:
            raise RuntimeError(f"Flash warmup failed: {result['stderr'][-3000:]}")
    repetitions = []
    for i in range(repeats):
        result = run_process(command, cwd=vendor, env=env, timeout=timeout)
        (out_dir / f"repeat-{i+1}.stdout.log").write_text(result["stdout"], encoding="utf-8")
        (out_dir / f"repeat-{i+1}.stderr.log").write_text(result["stderr"], encoding="utf-8")
        if result["returncode"] != 0:
            raise RuntimeError(f"Flash repeat failed: {result['stderr'][-3000:]}")
        build, snaps = parse_flash(result["stdout"])
        if len(snaps) != 1 + len(workload["event_batches"]):
            raise ValueError(f"Flash snapshots {len(snaps)} != expected "
                             f"{1 + len(workload['event_batches'])}")
        repetitions.append({
            "build": build, "snapshots": snaps,
            "wall_seconds": result["wall_seconds"],
            "peak_rss_kib": result["peak_rss_kib_sampled"],
        })
    summary = []
    for pos in range(len(repetitions[0]["snapshots"])):
        rows = [r["snapshots"][pos] for r in repetitions]
        if len({r["loop"] for r in rows}) != 1:
            raise AssertionError(f"Flash full-snapshot loop verdict varies between repeats at snapshot {pos}")
        early_values = {r["early_loop_detected"] for r in rows}
        summary.append({
            "index": pos, "event": rows[0]["event"], "loop": rows[0]["loop"],
            "maintenance_ms": summarize([r["maintenance_ms"] for r in rows]),
            "early_detect_ms": summarize([r["early_detect_ms"] for r in rows]),
            "full_snapshot_verify_ms": summarize([r["full_snapshot_verify_ms"] for r in rows]),
            "early_loop_detected": rows[0]["early_loop_detected"],
            "early_detector_stable": len(early_values) == 1,
            "early_loop_detected_by_repeat": [r["early_loop_detected"] for r in rows],
            "update_to_detection_ms": summarize([r["update_to_detection_ms"] for r in rows]),
        })
    return {
        "status": "completed", "property": "loop-presence",
        "early_detector_stable_across_snapshots": all(
            row["early_detector_stable"] for row in summary[1:]
        ),
        "verification_scope": "Flash InverseModel plus predicate-labelled full-network loop traversal; boolean snapshot verdict",
        "update_protocol": "atomic multi-rule miniBatch followed by one loop check",
        "warmups": warmups, "repeats": repeats,
        "initial_build_ms": summarize([r["build"]["build_ms"] for r in repetitions]),
        "initial_verify_ms": summarize([r["build"]["verify_ms"] for r in repetitions]),
        "wall_seconds": summarize([r["wall_seconds"] for r in repetitions]),
        "peak_rss_mib_sampled": summarize([r["peak_rss_kib"] / 1024 for r in repetitions]),
        "snapshots": summary, "raw_repetitions": repetitions,
    }


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)


def parse_apkeep(stdout: str) -> dict[str, list[float]]:
    text = strip_ansi(stdout)
    patterns = {
        "updates": r"Number of updates:\s*(\d+)",
        "total_ms": r"Total time:\s*([0-9.]+)ms",
        "property_ms": r"Check property time:\s*([0-9.]+)ms",
        "average_update_us": r"Average update time:\s*([0-9.]+)us",
        "loop_witness_count": r"Number of loops:\s*(\d+)",
        "memory_mb": r"Memory Usage:\s*([0-9.]+)MB",
    }
    return {key: [float(v) for v in re.findall(pattern, text)]
            for key, pattern in patterns.items()}


def run_apkeep(workload: dict[str, Any], *, out_dir: Path, warmups: int,
               repeats: int, heap: str, timeout: int) -> dict[str, Any]:
    vendor = EXP2 / "vendor" / "apkeep"
    jar = vendor / "target" / "apkeep-1.0.0.jar"
    if not jar.is_file():
        raise FileNotFoundError(f"APKeep JAR not found: {jar}")
    if shutil.which("script") is None:
        raise RuntimeError("APKeep requires util-linux 'script' for its JLine pseudo-terminal")
    config = out_dir / "apkeep-config"
    if config.exists():
        shutil.rmtree(config)
    event_count = export_apkeep(workload, config, f"dsrvm_rq2_{out_dir.name}")
    java_home = Path(os.environ.get(
        "JAVA_HOME_APKEEP", "/usr/lib/jvm/java-11-openjdk-amd64"))
    env = clean_env(java_home)
    java_opts = shlex.split(os.environ.get("APKEEP_JAVA_OPTS", f"-Xms256m -Xmx{heap}"))
    java_cmd = shlex.join([
        str(java_home / "bin" / "java"), *java_opts, "-jar", str(jar.resolve())
    ])
    commands = [f"init {config.resolve()}",
                f"update {(config / 'initial').resolve()}", "dump loops"]
    for i in range(1, event_count + 1):
        commands.extend([f"update {(config / f'event-{i:06d}').resolve()}", "dump loops"])
    commands.append("exit")
    input_text = "\n".join(commands) + "\n"
    command = ["script", "-q", "-e", "-c", java_cmd, "/dev/null"]

    def one_run(label: str) -> dict[str, Any]:
        result = run_process(command, cwd=vendor, env=env, input_text=input_text,
                             timeout=timeout)
        (out_dir / f"{label}.stdout.log").write_text(result["stdout"], encoding="utf-8")
        (out_dir / f"{label}.stderr.log").write_text(result["stderr"], encoding="utf-8")
        if result["returncode"] != 0:
            raise RuntimeError(f"APKeep failed ({label}): {result['stdout'][-2500:]}\n"
                               f"{result['stderr'][-2500:]}")
        parsed = parse_apkeep(result["stdout"])
        lengths = {len(values) for values in parsed.values()}
        if lengths != {event_count + 1}:
            raise ValueError(f"APKeep summary rows {lengths}; expected {event_count + 1}")
        return {
            "parsed": parsed, "wall_seconds": result["wall_seconds"],
            "peak_rss_kib": result["peak_rss_kib_sampled"],
        }

    for i in range(warmups):
        one_run(f"warmup-{i+1}")
    reps = [one_run(f"repeat-{i+1}") for i in range(repeats)]
    event_summary = []
    for pos in range(1, event_count + 1):
        loop_counts = {r["parsed"]["loop_witness_count"][pos] for r in reps}
        event_summary.append({
            "index": pos,
            "native_average_update_us": summarize([
                r["parsed"]["average_update_us"][pos] for r in reps]),
            "native_property_ms": summarize([
                r["parsed"]["property_ms"][pos] for r in reps]),
            "affected_update_loop_witness_count": summarize([
                r["parsed"]["loop_witness_count"][pos] for r in reps]),
            "witness_count_stable_across_repeats": len(loop_counts) == 1,
        })
    return {
        "status": "completed", "property": "incremental loop detection",
        "verification_scope": (
            "APKeep affected-update loop witnesses. Its public evaluator does not expose "
            "a resettable full-network current-loop snapshot API; do not compare these "
            "witness counts to DSRVM/Flash full-snapshot loop booleans."
        ),
        "update_protocol": "sequential primitive updates; replace split into a separately verified remove then add",
        "warmups": warmups, "repeats": repeats, "event_count": event_count,
        "initial_install_average_update_us": summarize([
            r["parsed"]["average_update_us"][0] for r in reps]),
        "initial_install_total_ms": summarize([
            r["parsed"]["total_ms"][0] for r in reps]),
        "events": event_summary,
        "wall_seconds": summarize([r["wall_seconds"] for r in reps]),
        "peak_rss_mib_sampled": summarize([r["peak_rss_kib"] / 1024 for r in reps]),
        "raw_repetitions": reps,
    }


def find_tulkun_jar(root: Path) -> Path:
    candidates = [root / "Tulkun.jar", root / "target" / "Tulkun.jar"]
    candidates.extend(p for p in root.rglob("*.jar")
                      if not any(x in p.name.lower()
                                 for x in ("sources", "javadoc", "original")))
    candidates = [p for p in candidates if p.is_file()]
    if not candidates:
        raise FileNotFoundError(f"No Tulkun executable JAR found under {root}")
    return max(candidates, key=lambda p: p.stat().st_size)


def parse_tulkun_pairs(stdout: str) -> dict[str, bool]:
    latest = {}
    pattern = re.compile(
        r"invariants:\s*\((.*?),\s*(.*?)\)\s*,\s*result:\s*(true|false)", re.I)
    for line in strip_ansi(stdout).splitlines():
        match = pattern.search(line)
        if not match:
            continue
        path = match.group(2).strip().strip("'\" ")
        if ".*" not in path:
            continue
        source, destination = path.split(".*", 1)
        source = source.strip("'\" ")
        destination = destination.strip("'\" ")
        latest[f"{source}->{destination}"] = match.group(3).lower() == "true"
    return latest


TULKUN_RESULT_PATTERN = re.compile(
    r"invariants:\s*\((.*?),\s*(.*?)\)\s*,\s*result:\s*(true|false)", re.I
)


def parse_tulkun_snapshot_result_lines(
    output: str, expected_pairs: set[str]
) -> dict[str, bool]:
    """Parse a complete snapshot and reject duplicate, missing, or unknown pairs."""
    observed: dict[str, bool] = {}
    errors: list[str] = []
    invariant_lines = [
        (line_no, line)
        for line_no, line in enumerate(strip_ansi(output).splitlines(), start=1)
        if "invariants:" in line.lower()
    ]

    for line_no, line in invariant_lines:
        match = TULKUN_RESULT_PATTERN.search(line)
        if not match:
            errors.append(f"line {line_no}: malformed invariant result")
            continue
        path = match.group(2).strip().strip("'\\\" ")
        if path.count(".*") != 1:
            errors.append(f"line {line_no}: unexpected invariant path {path!r}")
            continue
        source, destination = (
            token.strip().strip("'\\\" ") for token in path.split(".*", 1)
        )
        pair = f"{source}->{destination}"
        if pair not in expected_pairs:
            errors.append(f"line {line_no}: unexpected endpoint pair {pair}")
            continue
        if pair in observed:
            errors.append(f"line {line_no}: duplicate endpoint pair {pair}")
            continue
        observed[pair] = match.group(3).lower() == "true"

    missing = sorted(expected_pairs - set(observed))
    if missing:
        errors.append(f"missing endpoint pairs: {missing[:12]}")
    if len(invariant_lines) != len(expected_pairs):
        errors.append(
            f"snapshot emitted {len(invariant_lines)} invariant lines; "
            f"expected exactly {len(expected_pairs)}"
        )
    if errors:
        raise ValueError(
            "Invalid complete Tulkun snapshot: " + "; ".join(errors[:12])
        )
    return observed


def parse_tulkun_snapshot_ingress_count(stdout: str) -> int | None:
    """Return the unique v4 ingress-count marker, or None if malformed/absent."""
    text = strip_ansi(stdout)
    pattern = re.compile(
        r"^DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT=(\d+)\s*$",
        re.M,
    )
    matches = pattern.findall(text)
    return int(matches[0]) if len(matches) == 1 else None


def parse_tulkun_final_snapshot_pairs(
    stdout: str,
    expected_pairs: set[str],
    expected_ingress_count: int,
) -> dict[str, bool]:
    """Strictly parse the v4 ingress-only final snapshot."""
    text = strip_ansi(stdout)
    begin = "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_BEGIN"
    end = "DSRVM_FINAL_INCREMENTAL_SNAPSHOT_END"
    if text.count(begin) != 1 or text.count(end) != 1:
        raise ValueError("expected exactly one begin marker and one end marker")
    begin_at = text.index(begin)
    end_at = text.index(end)
    if begin_at >= end_at:
        raise ValueError("final snapshot markers are out of order")

    section = text[begin_at + len(begin):end_at]
    ingress_count = parse_tulkun_snapshot_ingress_count(section)
    if ingress_count is None:
        raise ValueError("missing, duplicate, or malformed ingress-count marker")
    if ingress_count != expected_ingress_count:
        raise ValueError(
            f"ingress count {ingress_count} != expected {expected_ingress_count}"
        )

    return parse_tulkun_snapshot_result_lines(section, expected_pairs)


def parse_tulkun_final_snapshot_time_ns(stdout: str) -> int | None:
    """Return the measured duration of the non-FIB-mutating final verdict sweep."""
    match = re.search(
        r"DSRVM_FINAL_INCREMENTAL_SNAPSHOT_TIME_NS=(\d+)",
        strip_ansi(stdout),
    )
    return int(match.group(1)) if match else None


def parse_tulkun_times(stdout: str) -> list[dict[str, Any]]:
    text = strip_ansi(stdout)
    output = []
    pattern = r"verification time:\s*\[([^\]]*)\]\s*,\s*avg:\s*([0-9.]+)ms"
    for match in re.finditer(pattern, text):
        values = []
        for token in match.group(1).split(","):
            try:
                values.append(float(token.strip()))
            except ValueError:
                pass
        output.append({"task_times_raw": values, "average_ms": float(match.group(2))})
    return output


def parse_tulkun_runtime_errors(stderr: str) -> list[str]:
    """Extract asynchronous verifier exceptions that may not change Java's exit code."""
    errors = []
    for line in stderr.splitlines():
        line = line.strip()
        if (
            "java.util.concurrent.ExecutionException" in line
            or line.startswith("Caused by:")
            or line.startswith("Exception in thread ")
        ):
            if line not in errors:
                errors.append(line)
    return errors


def parse_tulkun_update_warnings(stderr: str) -> list[str]:
    """Detect rejected FIB changes that Tulkun logs without failing the process."""
    rejected = []
    for line in stderr.splitlines():
        line = line.strip()
        if (
            "rule is not exists" in line
            or "rule change type error" in line
        ):
            if line not in rejected:
                rejected.append(line)
    return rejected


def run_tulkun(workload: dict[str, Any], *, out_dir: Path, warmups: int,
               repeats: int, heap: str, timeout: int) -> dict[str, Any]:
    vendor = EXP2 / "vendor" / "tulkun"

    # Require the reproducibly built JAR containing our narrow compatibility
    # patch. The upstream Git HEAD remains pinned and is restored after build.
    patch_id = "tulkun-compatibility-v4"
    patch_file = HERE / "patches" / f"{patch_id}.patch"
    marker = vendor / "target" / f"dsrvm-{patch_id}.txt"
    if not patch_file.is_file() or not marker.is_file():
        raise RuntimeError(
            "Tulkun compatibility-patched JAR is not built. "
            "Run: bash patch_tulkun_v4_local.sh"
        )
    patch_sha256 = file_sha256(patch_file)
    marker_text = marker.read_text(encoding="utf-8")
    required_marker = (
        f"upstream_revision={EXPECTED_BASELINE_REVISIONS['tulkun']}\n"
        f"patch_id={patch_id}\n"
        f"patch_sha256={patch_sha256}\n"
    )
    if marker_text != required_marker:
        raise RuntimeError(
            "Tulkun JAR patch marker does not match the checked-in patch. "
            "Rebuild with: bash patch_tulkun_v4_local.sh"
        )
    source_patch = {
        "id": patch_id,
        "sha256": patch_sha256,
        "application": "local source patch applied from the pinned upstream revision; patched sources remain in the checkout",
        "upstream_revision": EXPECTED_BASELINE_REVISIONS["tulkun"],
    }

    jar = find_tulkun_jar(vendor)
    java_home = Path(os.environ.get(
        "JAVA_HOME_TULKUN", "/usr/lib/jvm/java-8-openjdk-amd64"))
    env = clean_env(java_home)
    metadata = workload.get("metadata", {})
    config_name = (
        f"dsrvm_rq2_k{metadata.get('k', 'x')}_b{metadata.get('impact_batch_size', 'x')}"
        f"_s{metadata.get('seed', 'x')}"
    )
    config_dir = vendor / "config" / config_name
    if config_dir.exists():
        shutil.rmtree(config_dir)
    sequence_count, pair_count = export_tulkun(workload, config_dir)
    python_exec = Path(os.environ.get(
        "PYTHON_TULKUN", str(vendor / ".venv" / "bin" / "python")))
    query_count = generate_tulkun_dpvnet(
        vendor, config_dir, list(workload["destination_edges"]), python_exec)
    if query_count != pair_count:
        raise ValueError(f"Tulkun generated {query_count} endpoint queries; expected {pair_count}")
    expected_pairs = {
        f"{source}->{destination}"
        for source in workload["destination_edges"]
        for destination in workload["destination_edges"]
        if source != destination
    }
    if len(expected_pairs) != pair_count:
        raise ValueError(
            f"Expected endpoint-pair set has {len(expected_pairs)} entries; "
            f"exporter reported {pair_count}"
        )

    # Preserve the exact generated input configuration with the run outputs.
    config_snapshot = out_dir / "generated-config"
    if config_snapshot.exists():
        shutil.rmtree(config_snapshot)
    shutil.copytree(config_dir, config_snapshot)

    java_opts = shlex.split(os.environ.get("TULKUN_JAVA_OPTS", f"-Xms256m -Xmx{heap}"))
    command = [
        str(java_home / "bin" / "java"), *java_opts, "-jar", str(jar.resolve()),
        "is", config_name, "-t", str(sequence_count), "--thread_pool_size", "1",
        "--show_result",
    ]

    def one_run(label: str) -> dict[str, Any]:
        result = run_process(command, cwd=vendor, env=env, timeout=timeout)
        (out_dir / f"{label}.stdout.log").write_text(result["stdout"], encoding="utf-8")
        (out_dir / f"{label}.stderr.log").write_text(result["stderr"], encoding="utf-8")
        if result["returncode"] != 0:
            raise RuntimeError(f"Tulkun failed ({label}): {result['stdout'][-2500:]}\n"
                               f"{result['stderr'][-2500:]}")
        ingress_count = parse_tulkun_snapshot_ingress_count(result["stdout"])
        snapshot_validation_error = None
        try:
            pairs = parse_tulkun_final_snapshot_pairs(
                result["stdout"], expected_pairs, pair_count
            )
        except ValueError as exc:
            pairs = {}
            snapshot_validation_error = str(exc)
        trace_log_pairs = parse_tulkun_pairs(result["stdout"])
        final_snapshot_sweep_time_ns = parse_tulkun_final_snapshot_time_ns(
            result["stdout"]
        )
        wall_seconds_excluding_sweep = max(
            0.0,
            result["wall_seconds"] - (
                final_snapshot_sweep_time_ns / 1e9
                if final_snapshot_sweep_time_ns is not None else 0.0
            ),
        )
        time_summaries = parse_tulkun_times(result["stdout"])
        runtime_errors = parse_tulkun_runtime_errors(result["stderr"])
        update_warnings = parse_tulkun_update_warnings(result["stderr"])
        return {
            "pair_results": pairs, "pair_result_count": len(pairs),
            "final_snapshot_marker_present": (
                result["stdout"].count("DSRVM_FINAL_INCREMENTAL_SNAPSHOT_BEGIN") == 1
                and result["stdout"].count("DSRVM_FINAL_INCREMENTAL_SNAPSHOT_END") == 1
            ),
            "ingress_count": ingress_count,
            "snapshot_validation_error": snapshot_validation_error,
            "final_snapshot_sweep_time_ns": final_snapshot_sweep_time_ns,
            "trace_log_last_emitted_pair_results": trace_log_pairs,
            "time_summaries": time_summaries,
            "runtime_errors": runtime_errors,
            "update_warnings": update_warnings,
            "wall_seconds": result["wall_seconds"],
            "wall_seconds_excluding_final_snapshot_sweep": wall_seconds_excluding_sweep,
            "peak_rss_kib": result["peak_rss_kib_sampled"],
        }

    warmup_results = [one_run(f"warmup-{i+1}") for i in range(warmups)]
    reps = [one_run(f"repeat-{i+1}") for i in range(repeats)]

    # Independently verify the exact final FIB from a clean Tulkun instance.
    # IncrementalEvaluator only emits invariants whose verdict changes, so
    # taking the last line for each pair can otherwise combine observations
    # from different sequence positions. BurstEvaluator loads rule_final/ and
    # rechecks the complete pair set from one static final-state snapshot.
    final_rule_path = config_dir / "rule_final"
    final_command = [
        str(java_home / "bin" / "java"), *java_opts, "-jar", str(jar.resolve()),
        "bs", config_name, "-t", "1", "--thread_pool_size", "1",
        "--show_result", "--rule_path", str(final_rule_path.resolve()),
    ]
    final_snapshot_run = run_process(
        final_command, cwd=vendor, env=env, timeout=timeout
    )
    (out_dir / "final-state.stdout.log").write_text(
        final_snapshot_run["stdout"], encoding="utf-8"
    )
    (out_dir / "final-state.stderr.log").write_text(
        final_snapshot_run["stderr"], encoding="utf-8"
    )
    static_snapshot_validation_error = None
    try:
        final_snapshot_pairs = parse_tulkun_snapshot_result_lines(
            final_snapshot_run["stdout"], expected_pairs
        )
    except ValueError as exc:
        final_snapshot_pairs = {}
        static_snapshot_validation_error = str(exc)
    final_snapshot_runtime_errors = parse_tulkun_runtime_errors(
        final_snapshot_run["stderr"]
    )
    final_snapshot_update_warnings = parse_tulkun_update_warnings(
        final_snapshot_run["stderr"]
    )
    final_snapshot_status = (
        "completed"
        if final_snapshot_run["returncode"] == 0
        and static_snapshot_validation_error is None
        and len(final_snapshot_pairs) == pair_count
        and not final_snapshot_runtime_errors
        and not final_snapshot_update_warnings
        else "incomplete"
    )
    final_state_snapshot = {
        "status": final_snapshot_status,
        "pair_result_count": len(final_snapshot_pairs),
        "expected_pair_count": pair_count,
        "pair_results": final_snapshot_pairs,
        "snapshot_validation_error": static_snapshot_validation_error,
        "runtime_errors": final_snapshot_runtime_errors,
        "update_warnings": final_snapshot_update_warnings,
        "returncode": final_snapshot_run["returncode"],
        "wall_seconds": final_snapshot_run["wall_seconds"],
        "peak_rss_kib_sampled": final_snapshot_run["peak_rss_kib_sampled"],
        "verification_mode": "BurstEvaluator over complete exported final FIB",
        "timing_role": "correctness diagnostic only; excluded from incremental timing metrics",
    }

    all_runs_for_snapshot_validation = warmup_results + reps
    complete = all(
        r["pair_result_count"] == pair_count
        and r["final_snapshot_marker_present"]
        and r["ingress_count"] == pair_count
        and r["snapshot_validation_error"] is None
        and r["final_snapshot_sweep_time_ns"] is not None
        for r in all_runs_for_snapshot_validation
    )
    canonical = reps[0]["pair_results"]
    stable = complete and all(r["pair_results"] == canonical for r in reps[1:])
    task_time_lengths = [
        len(r["time_summaries"][0]["task_times_raw"]) if r["time_summaries"] else 0
        for r in reps
    ]
    task_times_complete = all(length == sequence_count for length in task_time_lengths)
    update_time_by_event = []
    if task_times_complete:
        for event_index in range(sequence_count):
            update_time_by_event.append({
                "event": event_index + 1,
                "task_time_ms": summarize([
                    r["time_summaries"][0]["task_times_raw"][event_index] / 1e6
                    for r in reps
                ]),
            })
    all_runs = warmup_results + reps
    runtime_errors = sorted({
        error for run in all_runs for error in run["runtime_errors"]
    })
    update_warnings = sorted({
        warning for run in all_runs for warning in run["update_warnings"]
    })
    runtime_clean = not runtime_errors
    updates_clean = not update_warnings
    status = (
        "runtime-error" if not runtime_clean
        else "update-rejected" if not updates_clean
        else "completed" if (
            complete and stable and task_times_complete
            and final_state_snapshot["status"] == "completed"
        )
        else "needs-output-validation"
    )
    return {
        "status": status,
        "runtime_errors_absent": runtime_clean,
        "runtime_errors": runtime_errors,
        "update_warnings_absent": updates_clean,
        "update_warnings": update_warnings,
        "per_repeat_runtime_error_count": [len(r["runtime_errors"]) for r in reps],
        "warmup_runtime_error_count": [len(r["runtime_errors"]) for r in warmup_results],
        "per_repeat_update_warning_count": [len(r["update_warnings"]) for r in reps],
        "warmup_update_warning_count": [len(r["update_warnings"]) for r in warmup_results],
        "property": "endpoint-pair reachability",
        "source_patch": source_patch,
        "verification_scope": (
            "Tulkun ordered edge-switch pairs; destination /24 packet-space; Planner "
            "generates path queries bounded by shortest+2, matching its public evaluation convention."
        ),
        "update_protocol": "sequential single-rule delete/insert primitives; every replacement is delete then insert and DSRVM uses the identical trace",
        "warmups": warmups, "repeats": repeats,
        "sequence_event_count": sequence_count,
        "expected_endpoint_pair_queries": pair_count,
        "planner_endpoint_pair_queries": query_count,
        "per_repeat_pair_result_count": [r["pair_result_count"] for r in reps],
        "warmup_pair_result_count": [r["pair_result_count"] for r in warmup_results],
        "per_repeat_ingress_count": [r["ingress_count"] for r in reps],
        "warmup_ingress_count": [r["ingress_count"] for r in warmup_results],
        "per_repeat_snapshot_validation_error": [
            r["snapshot_validation_error"] for r in reps
        ],
        "warmup_snapshot_validation_error": [
            r["snapshot_validation_error"] for r in warmup_results
        ],
        "final_state_snapshot_validation_error": static_snapshot_validation_error,
        "snapshot_outputs_complete": complete,
        "pair_results_stable_across_repeats": stable,
        "per_repeat_update_task_time_count": task_time_lengths,
        "update_task_times_complete": task_times_complete,
        "native_update_to_result_ms_by_event": update_time_by_event,
        "configuration_path": str(config_snapshot),
        "vendor_configuration_path": str(config_dir),
        "pair_result_semantics": (
            "v4 ingress-only Node.showIngressResult sweep after the last incremental "
            "event; exactly one result is required for each ordered edge-pair query, "
            "with complete ingress successor inputs; reporting refreshes result caches "
            "but does not change forwarding rules"
        ),
        "final_pair_results": canonical,
        "incremental_log_last_emitted_pair_results": (
            reps[0]["trace_log_last_emitted_pair_results"]
        ),
        "per_repeat_final_snapshot_marker_present": [
            r["final_snapshot_marker_present"] for r in reps
        ],
        "final_state_snapshot": final_state_snapshot,
        "time_summaries": [r["time_summaries"] for r in reps],
        "final_snapshot_sweep_seconds": summarize([
            r["final_snapshot_sweep_time_ns"] / 1e9 for r in reps
            if r["final_snapshot_sweep_time_ns"] is not None
        ]) if any(r["final_snapshot_sweep_time_ns"] is not None for r in reps) else None,
        "wall_seconds": summarize([
            r["wall_seconds_excluding_final_snapshot_sweep"] for r in reps
        ]),
        "wall_seconds_including_final_snapshot": summarize([
            r["wall_seconds"] for r in reps
        ]),
        "peak_rss_mib_sampled": summarize([r["peak_rss_kib"] / 1024 for r in reps]),
        "raw_repetitions": reps,
    }


def validate_flash(flash: dict[str, Any], dsrvm: dict[str, Any]) -> dict[str, Any]:
    comparisons = {}
    observed = [row["loop"] for row in flash["snapshots"]]
    for engine in ("incremental-safe-set", "incremental-fec"):
        expected = dsrvm_loop_bools(get_dsrvm_result(dsrvm, engine, "loop")["verdicts"])
        if len(expected) != len(observed):
            comparisons[engine] = {"status": "inconclusive",
                                   "reason": f"snapshot count DSRVM={len(expected)}, Flash={len(observed)}"}
            continue
        mismatches = [{"snapshot": i, "dsrvm": expected[i], "flash": observed[i]}
                      for i in range(len(expected)) if expected[i] != observed[i]]
        comparisons[engine] = {
            "status": "match" if not mismatches else "mismatch",
            "snapshot_count": len(expected), "mismatches": mismatches,
            "compared_property": "boolean loop presence",
        }
    return comparisons


def validate_tulkun(tulkun: dict[str, Any], dsrvm: dict[str, Any],
                    endpoints: list[str]) -> dict[str, Any]:
    expected = dsrvm_final_reach(
        get_dsrvm_result(dsrvm, "incremental-safe-set", "reach")["verdicts"],
        endpoints)

    def compare_pairs(observed: dict[str, bool]) -> dict[str, Any]:
        if len(observed) != len(expected):
            return {
                "status": "inconclusive",
                "expected_pairs": len(expected),
                "observed_pairs": len(observed),
                "missing_pairs": sorted(set(expected) - set(observed)),
                "extra_pairs": sorted(set(observed) - set(expected)),
                "mismatches": [],
            }
        mismatches = [
            {"pair": pair, "dsrvm": expected[pair], "tulkun": observed[pair]}
            for pair in sorted(expected) if expected[pair] != observed[pair]
        ]
        return {
            "status": "match" if not mismatches else "mismatch",
            "pair_count": len(expected),
            "mismatches": mismatches,
        }

    incremental_comparison = compare_pairs(tulkun.get("final_pair_results", {}))
    final_snapshot = tulkun.get("final_state_snapshot", {})
    static_comparison = compare_pairs(final_snapshot.get("pair_results", {}))
    if final_snapshot.get("status") != "completed":
        static_comparison["status"] = "inconclusive"
        static_comparison["reason"] = (
            "The independent BurstEvaluator check did not return all expected "
            "final-state endpoint-pair results without runtime errors."
        )
        static_comparison["runtime_errors"] = final_snapshot.get("runtime_errors", [])
        static_comparison["update_warnings"] = final_snapshot.get("update_warnings", [])

    comparison = {
        "compared_property": "final edge-to-edge reachability under destination /24",
        "pair_count": len(expected),
        "live_incremental_final_snapshot": incremental_comparison,
        "final_static_fib": static_comparison,
        # Retain the original top-level mismatch field for compatibility;
        # it describes the incremental-run output only.
        "mismatches": incremental_comparison.get("mismatches", []),
    }

    if tulkun.get("status") != "completed":
        comparison["status"] = "inconclusive"
        comparison["reason"] = (
            "Tulkun's incremental run is not cleanly completed: "
            f"status={tulkun.get('status')}; runtime exceptions, rejected-update "
            "warnings, or incomplete per-event timing prevent a correctness pass."
        )
        comparison["runtime_errors"] = tulkun.get("runtime_errors", [])
        comparison["update_warnings"] = tulkun.get("update_warnings", [])
    elif static_comparison["status"] == "inconclusive":
        comparison["status"] = "inconclusive"
        comparison["reason"] = static_comparison["reason"]
    elif (incremental_comparison["status"] != "match"
          or static_comparison["status"] != "match"):
        comparison["status"] = "mismatch"
    else:
        comparison["status"] = "match"
    return comparison


def markdown_summary(result: dict[str, Any]) -> str:
    lines = [
        "# DSRVM external-baseline comparison", "",
        f"- Topology: k={result['workload']['k']}, seed={result['workload']['seed']}, "
        f"batch size={result['workload']['batch_size']}",
        f"- Atomic workload SHA-256: {result['workload']['atomic_sha256']}",
        f"- Warmups / measured repeats: {result['protocol']['warmups']} / {result['protocol']['repeats']}",
        "", "## Comparability protocol", "",
        "| Tool | Property | Update unit | Verdict scope |",
        "|---|---|---|---|",
        "| DSRVM | Loop + reachability | Atomic batch or one rule, matching each derived workload | Full per-class; endpoint reachability projected to edge switches |",
        "| Flash | Loop | Atomic multi-rule batch | Native EarlyDetector event detection plus full-snapshot boolean oracle |",
        "| Tulkun | Reachability | One rule; replacement split into delete then insert | Ordered edge-pair queries, destination /24, shortest+2 path bound |",
        "| APKeep | Loop detection | Primitive one-rule events; replace split remove/add | Affected-update loop witnesses, not a full-state snapshot API |",
        "",
        "APKeep witness counts are reported separately and are not used for full-snapshot equality or a direct speed ranking. Tulkun's timing includes its distributed single-machine simulation; it is not treated as a centralized verifier-only latency. The reported Tulkun wall time excludes its non-FIB-mutating final-result sweep, whose duration and raw inclusive wall time are retained separately.",
        "", "## Correctness checks", "",
    ]
    for name, checks in result.get("validation", {}).items():
        lines.append(f"### {name}")
        if "status" in checks:
            lines.append(f"- Status: **{checks['status']}**")
            if "live_incremental_final_snapshot" in checks:
                incremental = checks["live_incremental_final_snapshot"]
                static = checks.get("final_static_fib", {})
                lines.append(
                    "- Live incremental final-snapshot mismatches: "
                    f"{len(incremental.get('mismatches', []))} "
                    f"({incremental.get('status', 'not available')})"
                )
                lines.append(
                    "- Static final-FIB check: "
                    f"**{static.get('status', 'not available')}**"
                )
                lines.append(
                    f"- Static final-FIB mismatches: {len(static.get('mismatches', []))}"
                )
            elif "mismatches" in checks:
                lines.append(f"- Mismatches: {len(checks['mismatches'])}")
            if "reason" in checks:
                lines.append(f"- Reason: {checks['reason']}")
        else:
            lines.append(f"- {json.dumps(checks, sort_keys=True)}")
        lines.append("")
    lines += [
        "## External runtime and memory", "",
        "| Tool | Median wall time (s) | P95 wall time (s) | Median sampled peak RSS (MiB) |",
        "|---|---:|---:|---:|",
    ]
    for name, item in result.get("baselines", {}).items():
        wall = item.get("wall_seconds", {})
        mem = item.get("peak_rss_mib_sampled", {})
        lines.append(f"| {name} | {wall.get('median')} | {wall.get('p95')} | {mem.get('median')} |")
    if "flash" in result.get("baselines", {}):
        lines += [
            "", "## Flash native EarlyDetector event metrics", "",
            "| Snapshot | Event | Native update-to-detection median (ms) | P95 (ms) | Full-snapshot oracle median (ms) | Early loop found |",
            "|---:|---|---:|---:|---:|---|",
        ]
        for row in result["baselines"]["flash"]["snapshots"][1:]:
            lines.append(
                f"| {row['index']} | {row['event']} | "
                f"{row['update_to_detection_ms']['median']} | "
                f"{row['update_to_detection_ms']['p95']} | "
                f"{row['full_snapshot_verify_ms']['median']} | "
                f"{row['early_loop_detected']} |"
            )
    if "tulkun" in result.get("baselines", {}):
        tulkun = result["baselines"]["tulkun"]
        sweep = tulkun.get("final_snapshot_sweep_seconds") or {}
        raw_wall = tulkun.get("wall_seconds_including_final_snapshot") or {}
        lines += [
            "",
            f"- Tulkun non-FIB-mutating final-snapshot sweep median: {sweep.get('median')} s "
            f"(excluded from reported wall time; raw wall time including sweep: "
            f"{raw_wall.get('median')} s).",
            f"- Ingress results (warmup / measured repeats): "
            f"{tulkun.get('warmup_ingress_count')} / {tulkun.get('per_repeat_ingress_count')}.",
            f"- Strict snapshot output validation complete: "
            f"{tulkun.get('snapshot_outputs_complete')}.",
            f"- Static snapshot validation error: "
            f"{tulkun.get('final_state_snapshot_validation_error')}.",
            "", "## Tulkun native update-task metrics", "",
            "| Primitive event | Median task time (ms) | P95 (ms) |",
            "|---:|---:|---:|",
        ]
        for row in result["baselines"]["tulkun"].get("native_update_to_result_ms_by_event", []):
            lines.append(
                f"| {row['event']} | {row['task_time_ms']['median']} | "
                f"{row['task_time_ms']['p95']} |"
            )
    if "apkeep" in result.get("baselines", {}):
        lines += [
            "", "## APKeep affected-update metrics", "",
            "| Primitive event | Native average update median (us) | Property-check median (ms) | Loop witnesses median |",
            "|---:|---:|---:|---:|",
        ]
        for row in result["baselines"]["apkeep"]["events"]:
            lines.append(
                f"| {row['index']} | {row['native_average_update_us']['median']} | "
                f"{row['native_property_ms']['median']} | "
                f"{row['affected_update_loop_witness_count']['median']} |"
            )
    lines += [
        "", "## DSRVM update-to-verdict", "",
        "| Workload | Track | Engine | Median (ms) | P95 (ms) | P99 (ms) |",
        "|---|---|---|---:|---:|---:|",
    ]
    for label, data in result.get("dsrvm", {}).items():
        for row in data.get("results", []):
            stats = row.get("update_to_verdict_ms", {})
            lines.append(
                f"| {label} | {row.get('track')} | {row.get('engine')} | "
                f"{stats.get('median')} | {stats.get('p95')} | {stats.get('p99')} |"
            )
    lines += [
        "", "## Interpretation guardrails", "",
        "- Compare DSRVM atomic-batch measurements only with tools using the same batch boundary.",
        "- Flash uses InverseModel miniBatch and the native CE2D EarlyDetector. A separate PropertyChecker pass supplies the full-snapshot boolean oracle; its time is not counted as native early-detection latency.",
        "- Tulkun uses edge-to-edge destination-specific packet spaces and the upstream Planner's shortest+2 path query convention.",
        "- APKeep's public text interface lacks an atomic modify command. A replacement is two independently verified primitive operations.",
        "- Sampled RSS uses process-tree resident memory at 10 ms intervals and can miss shorter peaks.",
        "- A single seed and k value is a smoke run, not sufficient evidence for a paper-level performance claim.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, required=True)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--tools", nargs="+", choices=["flash", "apkeep", "tulkun"],
                        default=["flash", "apkeep", "tulkun"])
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--fec-min-saving", type=float, default=0.20)
    parser.add_argument("--java-heap", default="4g")
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--out-dir", type=Path, default=Path("output/external-baselines"))
    args = parser.parse_args()
    if args.k < 4 or args.k % 2:
        parser.error("--k must be an even integer >= 4")
    if args.batch_size < 1 or args.warmups < 0 or args.repeats < 1:
        parser.error("batch-size >=1, warmups >=0, repeats >=1 are required")
    if not 0 <= args.fec_min_saving <= 1:
        parser.error("fec-min-saving must be between 0 and 1")

    out_root = args.out_dir if args.out_dir.is_absolute() else EXP2 / args.out_dir
    out_root = out_root.resolve()
    stem = f"fat-tree-k{args.k}-b{args.batch_size}-s{args.seed}"
    out = out_root / stem
    out.mkdir(parents=True, exist_ok=True)
    atomic = make_workload(args.k, args.seed, args.batch_size)
    atomic_path = out / f"{stem}.atomic.workload.json"
    write_json(atomic_path, atomic)

    vendor_root = EXP2 / "vendor"
    revisions = {}
    for tool in args.tools:
        actual = git_revision(vendor_root / tool)
        expected = EXPECTED_BASELINE_REVISIONS[tool]
        if actual != expected:
            raise RuntimeError(
                f"{tool} checkout is {actual}, expected pinned revision {expected}; "
                "rerun setup_external_baselines.sh or correct the checkout before benchmarking"
            )
        revisions[tool] = actual

    result: dict[str, Any] = {
        "experiment": "DSRVM-RQ2-external-baselines",
        "baseline_revisions": revisions,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {
            "platform": platform.platform(), "python": platform.python_version(),
            "orchestrator_python": sys.executable,
            "dsrvm_python": os.environ.get("PYTHON_DSRVM", sys.executable),
            "tulkun_planner_python": os.environ.get(
                "PYTHON_TULKUN", str(EXP2 / "vendor" / "tulkun" / ".venv" / "bin" / "python")
            ),
            "java_homes": {
                "apkeep": os.environ.get("JAVA_HOME_APKEEP", "/usr/lib/jvm/java-11-openjdk-amd64"),
                "flash": os.environ.get("JAVA_HOME_FLASH", "/usr/lib/jvm/java-17-openjdk-amd64"),
                "tulkun": os.environ.get("JAVA_HOME_TULKUN", "/usr/lib/jvm/java-8-openjdk-amd64"),
            },
            "machine": platform.machine(), "logical_cpus": os.cpu_count(),
        },
        "workload": {
            "topology": "k-ary fat-tree", "k": args.k, "seed": args.seed,
            "batch_size": args.batch_size, "device_count": len(atomic["devices"]),
            "edge_count": len(atomic["destination_edges"]),
            "atomic_batch_count": len(atomic["event_batches"]),
            "atomic_update_count": sum(len(b["updates"]) for b in atomic["event_batches"]),
            "atomic_sha256": file_sha256(atomic_path),
        },
        "protocol": {
            "warmups": args.warmups, "repeats": args.repeats,
            "fec_min_saving": args.fec_min_saving, "java_heap": args.java_heap,
            "rss_sampling_interval_ms": 10, "single_thread_environment": True,
        },
        "dsrvm": {}, "baselines": {}, "validation": {},
        "artifacts": {"atomic_workload": str(atomic_path)},
    }

    if "flash" in args.tools:
        flash_dir = out / "flash"
        flash_dir.mkdir(exist_ok=True)
        dsrvm = run_dsrvm(
            atomic_path, k=args.k, seed=args.seed, batch_size=args.batch_size,
            track="loop", warmups=args.warmups, repeats=args.repeats,
            out_dir=out / "dsrvm-atomic-loop",
            fec_min_saving=args.fec_min_saving, timeout=args.timeout)
        result["dsrvm"]["atomic-loop"] = dsrvm
        flash = run_flash(
            atomic, out_dir=flash_dir, warmups=args.warmups, repeats=args.repeats,
            heap=args.java_heap, timeout=args.timeout)
        result["baselines"]["flash"] = flash
        result["validation"]["flash-vs-dsrvm"] = validate_flash(flash, dsrvm)
        result["artifacts"]["flash_workload"] = str(flash_dir / "flash-workload.txt")

    if "tulkun" in args.tools:
        rule_wl = per_rule_workload(atomic)
        rule_path = out / f"{stem}.tulkun-primitive.workload.json"
        write_json(rule_path, rule_wl)
        dsrvm = run_dsrvm(
            rule_path, k=args.k, seed=args.seed, batch_size=args.batch_size,
            track="reach", warmups=args.warmups, repeats=args.repeats,
            out_dir=out / "dsrvm-tulkun-primitive-reach",
            fec_min_saving=args.fec_min_saving, timeout=args.timeout)
        result["dsrvm"]["tulkun-primitive-reach"] = dsrvm
        tulkun_dir = out / "tulkun"
        tulkun_dir.mkdir(exist_ok=True)
        tulkun = run_tulkun(
            rule_wl, out_dir=tulkun_dir, warmups=args.warmups, repeats=args.repeats,
            heap=args.java_heap, timeout=args.timeout)
        result["baselines"]["tulkun"] = tulkun
        result["validation"]["tulkun-vs-dsrvm"] = validate_tulkun(
            tulkun, dsrvm, atomic["destination_edges"])
        result["artifacts"]["tulkun_primitive_workload"] = str(rule_path)
        result["artifacts"]["tulkun_config"] = tulkun["configuration_path"]

    if "apkeep" in args.tools:
        ap_wl = apkeep_workload(atomic)
        ap_path = out / f"{stem}.apkeep-primitive.workload.json"
        write_json(ap_path, ap_wl)
        dsrvm = run_dsrvm(
            ap_path, k=args.k, seed=args.seed, batch_size=args.batch_size,
            track="loop", warmups=args.warmups, repeats=args.repeats,
            out_dir=out / "dsrvm-apkeep-primitive-loop",
            fec_min_saving=args.fec_min_saving, timeout=args.timeout)
        result["dsrvm"]["apkeep-primitive-loop"] = dsrvm
        ap_dir = out / "apkeep"
        ap_dir.mkdir(exist_ok=True)
        apkeep = run_apkeep(
            ap_wl, out_dir=ap_dir, warmups=args.warmups, repeats=args.repeats,
            heap=args.java_heap, timeout=args.timeout)
        result["baselines"]["apkeep"] = apkeep
        result["validation"]["apkeep"] = {
            "status": "scope-limited",
            "note": "Affected-update loop witnesses only; no full-state equality claim.",
            "dsrvm_reference_result": dsrvm["_result_path"],
        }
        result["artifacts"]["apkeep_workload"] = str(ap_path)

    result_path = out / "external-baseline-results.json"
    summary_path = out / "external-baseline-summary.md"
    write_json(result_path, result)
    summary_path.write_text(markdown_summary(result), encoding="utf-8")
    print(f"Results JSON: {result_path}")
    print(f"Summary:      {summary_path}")
    print("Inspect correctness-validation statuses before comparing performance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
