#!/usr/bin/env python3
"""Run matched sequential comparisons: DSRVM/APKeep loops; DSRVM/Tulkun reachability."""
import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
EXP2_CODE = REPO_ROOT / "exp2"
sys.path.insert(0, str(EXP2_CODE))
sys.path.insert(0, str(HERE / "external_baselines"))
from fat_tree import workload as make_workload, _prefix_for_edge
from rq2_orchestrator import run_experiment
from sequentialize_workload import sequentialize
import export_apkeep
import run_apkeep_trace
import run_tulkun_trace


def sha(path):
    h = hashlib.sha256()
    path = Path(path)
    if path.is_file():
        h.update(path.read_bytes())
    else:
        for item in sorted(x for x in path.rglob("*") if x.is_file() and ".git" not in x.parts):
            h.update(item.relative_to(path).as_posix().encode("utf-8"))
            h.update(item.read_bytes())
    return h.hexdigest()


def git_info(path):
    try:
        sha_value = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "-C", str(path), "status", "--porcelain"],
            check=True, capture_output=True, text=True
        ).stdout.strip()
        return {"commit": sha_value, "dirty": bool(dirty)}
    except Exception:
        return {"commit": None, "dirty": None}


def find_jar(repo, expected):
    for name in expected:
        path = repo / name
        if path.is_file():
            return path
    names = [name.lower() for name in expected]
    found = [p for p in repo.rglob("*.jar")
             if p.name.lower() in names and not p.name.startswith("original-")]
    if len(found) == 1:
        return found[0]
    raise FileNotFoundError("Cannot locate executable jar in " + str(repo))


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def expected_reach(workload):
    active = {int(rule["id"]): dict(rule) for rule in workload["rules"]}
    for event in workload["event_batches"]:
        update = event["updates"][0]
        if update["op"] == "remove":
            active.pop(int(update["id"]))
        else:
            rule = dict(update["rule"])
            active[int(rule["id"])] = rule
    routes = {
        (rule["device"], str(rule["prefix"])): rule["out"]
        for rule in active.values() if rule.get("out") is not None
    }
    endpoints = workload["destination_edges"]
    result = set()
    for index, destination in enumerate(endpoints):
        prefix = _prefix_for_edge(index)
        for source in endpoints:
            if source == destination:
                continue
            current, visited = source, set()
            while current != destination and current not in visited:
                visited.add(current)
                current = routes.get((current, prefix))
                if current is None:
                    break
            if current == destination:
                result.add((source, destination))
    return result


def tulkun_pairs(result, endpoints):
    latest = {}
    tick = chr(96)
    for row in result.get("invariant_result_updates", []):
        path = row.get("path", "").replace(tick, "")
        if ".*" in path:
            left, right = path.split(".*", 1)
            source_match = re.search(r"([A-Za-z0-9_-]+)\\s*$", left)
            destination_match = re.match(r"\\s*([A-Za-z0-9_-]+)", right)
            if source_match and destination_match:
                source, destination = source_match.group(1), destination_match.group(1)
                if source in endpoints and destination in endpoints and source != destination:
                    latest[(source, destination)] = bool(row["result"])
    return latest


def prepare_workload(k, seed, batch_size, root, tulkun_repo, tulkun_python):
    stem = "fat-tree-k{}-b{}-s{}".format(k, batch_size, seed)
    folder = root / stem
    folder.mkdir(parents=True, exist_ok=False)
    atomic = make_workload(k, seed, batch_size)
    sequential = sequentialize(atomic)
    atomic_file = folder / "atomic.workload.json"
    sequential_file = folder / "sequential.workload.json"
    write_json(atomic_file, atomic)
    write_json(sequential_file, sequential)

    apkeep_config = folder / "apkeep-config"
    export_apkeep.export(sequential, apkeep_config)

    network = "dsrvm_" + root.name.replace("-", "_") + "_" + stem.replace("-", "_") + "_seq"
    (tulkun_repo / "config").mkdir(exist_ok=True)
    tulkun_config = tulkun_repo / "config" / network
    exporter = HERE / "external_baselines" / "export_tulkun.py"
    command = [
        str(tulkun_python), str(exporter), str(sequential_file),
        "--tulkun-repo", str(tulkun_repo), "--output", str(tulkun_config)
    ]
    exported = subprocess.run(command, cwd=HERE, capture_output=True,
                              text=True, timeout=3600)
    (folder / "tulkun-export.log").write_text(
        exported.stdout + "\n" + exported.stderr, encoding="utf-8"
    )
    if exported.returncode:
        raise RuntimeError("Tulkun export failed:\n" + exported.stdout + exported.stderr)

    return {
        "stem": stem, "folder": str(folder),
        "atomic_workload": str(atomic_file), "atomic_sha256": sha(atomic_file),
        "sequential_workload": str(sequential_file),
        "sequential_sha256": sha(sequential_file),
        "atomic_batches": len(atomic["event_batches"]),
        "sequential_events": len(sequential["event_batches"]),
        "apkeep_config": str(apkeep_config), "apkeep_config_sha256": sha(apkeep_config),
        "tulkun_network": network, "tulkun_config": str(tulkun_config),
        "tulkun_config_sha256": sha(tulkun_config),
        "endpoints": sequential["destination_edges"],
        "expected_final_reachability": sorted(
            [list(pair) for pair in expected_reach(sequential)]
        )
    }


def run_dsrvm(workload_file, engine, track, threshold):
    result = run_experiment(
        workload_file, engines=[engine], tracks=[track], worker_counts=[1],
        warmups=0, repeats=1, fec_min_savings=[threshold], audit_metrics=False
    )
    row = result["results"][0]
    if track == "reach":
        workload = json.loads(Path(workload_file).read_text(encoding="utf-8"))
        expected = expected_reach(workload)
        snapshots = row.get("verdicts") or []
        actual = set()
        if snapshots:
            for interval in snapshots[-1]:
                for pair in interval.get("observations", []):
                    if isinstance(pair, list) and len(pair) == 2:
                        actual.add(tuple(pair))
        row["external_scope_validation"] = {
            "status": "checked" if snapshots else "missing-verdicts",
            "expected_endpoint_pairs": len(expected),
            "observed_endpoint_pairs": len(actual),
            "matches_destination-prefix_reference_oracle": (
                actual == expected if snapshots else None
            ),
        }
    return row


def execute(task, context, output, args):
    kind, engine, track = task
    output.mkdir(parents=True, exist_ok=True)
    if kind == "dsrvm":
        result = run_dsrvm(
            Path(context["sequential_workload"]), engine, track, args.fec_threshold
        )
        write_json(output / "dsrvm.results.json", result)
        return {"tool": "DSRVM", "engine": engine, "track": track,
                "result_file": str(output / "dsrvm.results.json")}
    if kind == "apkeep":
        run_apkeep_trace.run(
            args.apkeep_jar, Path(context["apkeep_config"]), output,
            java=args.java, heap=args.heap, timeout=args.timeout
        )
        return {"tool": "APKeep", "track": "loop",
                "result_file": str(output / "apkeep.results.json")}
    if kind == "tulkun":
        result = run_tulkun_trace.run(
            args.tulkun_jar, args.tulkun_repo, context["tulkun_network"], output,
            java=args.java, heap=args.heap, threads=1, timeout=args.timeout
        )
        observed = tulkun_pairs(result, context["endpoints"])
        expected = set(tuple(pair) for pair in context["expected_final_reachability"])
        total = len(context["endpoints"]) * (len(context["endpoints"]) - 1)
        result["final_reachability_validation"] = {
            "status": "checked" if len(observed) == total else "incomplete-tool-output",
            "expected_pair_count": total,
            "observed_pair_count": len(observed),
            "matches_reference_oracle": (
                set(pair for pair, reachable in observed.items() if reachable) == expected
                if len(observed) == total else None
            )
        }
        write_json(output / "tulkun.results.json", result)
        return {"tool": "Tulkun", "track": "reach",
                "result_file": str(output / "tulkun.results.json")}
    raise ValueError("unknown task: " + repr(task))


def task_label(task):
    return "_".join(str(value) for value in task if value is not None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, nargs="+", default=[4])
    parser.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3, 4, 5])
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--order-seed", type=int, default=20261230)
    parser.add_argument("--fec-threshold", type=float, default=0.20)
    parser.add_argument("--heap", default="4g")
    parser.add_argument("--java", default="java")
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--out-dir", type=Path, default=Path("output/external-baseline-comparison"))
    parser.add_argument("--apkeep-repo", type=Path, default=Path("vendor/apkeep"))
    parser.add_argument("--tulkun-repo", type=Path, default=Path("vendor/tulkun"))
    parser.add_argument("--apkeep-jar", type=Path)
    parser.add_argument("--tulkun-jar", type=Path)
    parser.add_argument("--tulkun-python", type=Path)
    args = parser.parse_args()

    if args.repeats < 1 or args.batch_size < 1 or not args.seeds:
        parser.error("repeats and batch-size must be positive; seeds must be nonempty")
    if any(k < 4 or k % 2 for k in args.k):
        parser.error("all k values must be even and >=4")
    if not 0 <= args.fec_threshold <= 1:
        parser.error("--fec-threshold must be in [0,1]")

    apkeep_repo = (args.apkeep_repo if args.apkeep_repo.is_absolute()
                   else HERE / args.apkeep_repo).resolve()
    tulkun_repo = (args.tulkun_repo if args.tulkun_repo.is_absolute()
                   else HERE / args.tulkun_repo).resolve()
    args.apkeep_jar = args.apkeep_jar.resolve() if args.apkeep_jar else find_jar(
        apkeep_repo, ["apkeep-1.0.0.jar", "apkeep.jar"])
    args.tulkun_jar = args.tulkun_jar.resolve() if args.tulkun_jar else find_jar(
        tulkun_repo, ["Tulkun.jar", "Tulkun-1.0.0.jar"])
    if args.tulkun_python:
        tulkun_python = args.tulkun_python.resolve()
    else:
        candidate = tulkun_repo / ".venv" / "bin" / "python"
        tulkun_python = candidate if candidate.is_file() else Path(sys.executable)

    output = args.out_dir if args.out_dir.is_absolute() else HERE / args.out_dir
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-{:06d}".format(time.time_ns() % 1000000)
    run_root = output / run_id
    run_root.mkdir()

    try:
        java_version = subprocess.run(
            [args.java, "-version"], capture_output=True, text=True, timeout=20
        ).stderr.strip()
    except Exception as error:
        java_version = str(error)

    manifest = {
        "experiment": "DSRVM-APKeep-Tulkun sequential external comparison",
        "run_id": run_id,
        "host": {
            "platform": platform.platform(), "python": sys.version,
            "machine": platform.machine(), "processor": platform.processor(),
            "cpu_count": os.cpu_count(), "java_version": java_version
        },
        "repositories": {
            "DSRVM": git_info(HERE.parent.parent),
            "APKeep": git_info(apkeep_repo), "Tulkun": git_info(tulkun_repo)
        },
        "source_pins": {
            "APKeep": "7b71bff46f247ca623d39ccab65c03c0ec01cb6b",
            "Tulkun": "e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326",
            "Flash": "b22993080047daaa3ab8cf8b21ad665b5a10dc86"
        },
        "flash": {
            "status": "excluded from matched workload",
            "reason": "pinned artifact exposes native fixed-dataset consistency experiments, not this custom sequential trace"
        },
        "conditions": {
            "java_heap": args.heap, "dsrvm_workers": 1,
            "tulkun_thread_pool_size": 1, "fec_threshold": args.fec_threshold,
            "warmup_rounds": 1, "repeats": args.repeats,
            "execution_order_seed": args.order_seed, "timeout_seconds": args.timeout
        },
        "fairness_notes": [
            "Atomic source batches are expanded to single-rule sequential updates.",
            "Each replace becomes remove-old followed by add-new; DROP is represented by absence.",
            "APKeep is loop-only; it is not treated as a reachability baseline.",
            "Tulkun is endpoint-reachability-only; its native timer is simulated distributed critical-path time.",
            "No unqualified cross-tool latency ranking is produced because timer semantics differ.",
            "DSRVM engines validate every sequential snapshot with an independent graph-walk oracle."
        ]
    }
    write_json(run_root / "manifest.json", manifest)

    tasks = [
        ("dsrvm", "incremental-safe-set", "loop"),
        ("dsrvm", "incremental-fec-cached", "loop"),
        ("dsrvm", "incremental-fec", "loop"),
        ("apkeep", None, "loop"),
        ("dsrvm", "incremental-safe-set", "reach"),
        ("dsrvm", "incremental-fec-cached", "reach"),
        ("dsrvm", "incremental-fec", "reach"),
        ("tulkun", None, "reach")
    ]
    rng = random.Random(args.order_seed)
    workloads = []
    for k in args.k:
        for seed in args.seeds:
            context = prepare_workload(
                k, seed, args.batch_size, run_root, tulkun_repo, tulkun_python
            )
            write_json(Path(context["folder"]) / "workload_manifest.json", context)

            warm_order = list(tasks)
            rng.shuffle(warm_order)
            for index, task in enumerate(warm_order, 1):
                execute(
                    task, context,
                    Path(context["folder"]) / "warmup" /
                    "{:02d}-{}".format(index, task_label(task)), args
                )

            repetitions = []
            for repeat in range(1, args.repeats + 1):
                order = list(tasks)
                rng.shuffle(order)
                records = []
                for index, task in enumerate(order, 1):
                    record = execute(
                        task, context,
                        Path(context["folder"]) / "repeat-{:02d}".format(repeat) /
                        "{:02d}-{}".format(index, task_label(task)), args
                    )
                    records.append({"order": index, "task": task_label(task), **record})
                repetitions.append({"repeat": repeat, "execution_order": records})

            context["repetitions"] = repetitions
            workloads.append(context)
            write_json(Path(context["folder"]) / "comparison_manifest.json", context)

    summary = {
        "experiment": manifest["experiment"],
        "run_root": str(run_root),
        "manifest": str(run_root / "manifest.json"),
        "workloads": workloads,
        "interpretation": (
            "Compare DSRVM loop with APKeep loop; compare DSRVM reach with Tulkun reach. "
            "Keep DSRVM/APKeep native algorithm timings separate from Tulkun simulated "
            "critical-path time and outer process wall time."
        )
    }
    write_json(run_root / "comparison_summary.json", summary)
    print("Comparison run:", run_root)
    print("Manifest:", run_root / "manifest.json")
    print("Summary:", run_root / "comparison_summary.json")


if __name__ == "__main__":
    main()
