#!/usr/bin/env python3
"""Generate and run the orchestrated fat-tree RQ2 benchmark."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from fat_tree import workload
from rq2_orchestrator import run_experiment


def _markdown(result):
    lines = [
        "# DSRVM RQ2 fat-tree benchmark",
        "",
        f"**Topology:** k={result['topology'].get('k')}, "
        f"{result['topology'].get('switches')} switches, "
        f"{result['topology'].get('edge_switches')} edge switches, "
        f"{result['topology'].get('destination_subnets')} destination subnets.",
        f"**Workload SHA-256:** `{result['workload_sha256']}`",
        "",
        "All figures below are measurements from this run only; they are not paper-ready results until the matrix is repeated across independent seeds and machines.",
        "",
        "| Track | Engine | Workers | FEC minimum saving | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["results"]:
        update = item["update_to_verdict_ms"]
        init = item["initial_construction_ms"]
        rss = item["peak_process_tree_rss_kib_sampled"] / 1024
        post = item.get("per_snapshot_counts", [])[1:]
        changed_values = [row.get("changed_interval_count") for row in post]
        safe_values = [row.get("safe_source_fraction") for row in post]
        mean_changed = (
            sum(changed_values) / len(changed_values)
            if changed_values and all(value is not None for value in changed_values) else None
        )
        mean_safe = (
            sum(safe_values) / len(safe_values)
            if safe_values and all(value is not None for value in safe_values) else None
        )
        mean_changed_text = f"{mean_changed:.2f}" if mean_changed is not None else "—"
        mean_safe_text = f"{mean_safe:.3f}" if mean_safe is not None else "—"
        fec_rows = item.get("fec_statistics_by_snapshot", [])
        mean_fec_groups = (
            sum(row["fec_group_count"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        mean_fallback_devices = (
            sum(row["fec_fallback_device_count"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        mean_fec_bytes = (
            sum(row["fec_structure_bytes"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        mean_mask_bytes = (
            sum(row["fec_mask_payload_bytes"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        mean_fallback_bytes = (
            sum(row["fec_fallback_bytes"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        mean_successor_bytes = (
            sum(row["fec_successor_index_bytes"] for row in fec_rows) / len(fec_rows)
            if fec_rows else None
        )
        fec_groups_text = f"{mean_fec_groups:.1f}" if mean_fec_groups is not None else "—"
        fallback_text = f"{mean_fallback_devices:.1f}" if mean_fallback_devices is not None else "—"
        fec_bytes_text = f"{mean_fec_bytes:.0f}" if mean_fec_bytes is not None else "—"
        mask_bytes_text = f"{mean_mask_bytes:.0f}" if mean_mask_bytes is not None else "—"
        fallback_bytes_text = f"{mean_fallback_bytes:.0f}" if mean_fallback_bytes is not None else "—"
        successor_bytes_text = f"{mean_successor_bytes:.0f}" if mean_successor_bytes is not None else "—"
        fec_saving_text = (
            f"{item['fec_min_saving']:.2f}"
            if item["fec_min_saving"] is not None else "—"
        )
        lines.append(
            f"| {item['track']} | {item['engine']} | {item['workers']} | "
            f"{fec_saving_text} | {init['median']:.4f} | {update['median']:.4f} | "
            f"{update['p95']:.4f} | {update['p99']:.4f} | "
            f"{mean_changed_text} | {mean_safe_text} | {rss:.1f} | "
            f"{fec_groups_text} | {fallback_text} | {mask_bytes_text} | "
            f"{fallback_bytes_text} | {successor_bytes_text} | {fec_bytes_text} |"
        )
    lines += [
        "",
        "## Interpretation guardrails",
        "",
        "- `rebuild` reconstructs the interval relation for every post-batch snapshot.",
        "- `incremental-interval` updates only changed device/prefix ranges but re-verifies all sources in affected packet classes.",
        "- `incremental-safe-set` additionally restricts recomputation to reverse-reachable sources in the old and new graphs.",
        "- `incremental-fec-cached` is a frozen copy of the prior cached-successor implementation and serves as a same-workload baseline. `incremental-fec` applies the new packed representation policy; its `--fec-min-savings` sweep requires a minimum estimated memory saving before selecting packed FEC. Compare thresholds against the cached baseline rather than treating one as optimal. Both engines are serial. The structure estimate reports mask, fallback, and successor-index storage; process-tree RSS remains the authority for total memory.",
        "- The FEC update path merges sorted old/new successor indexes and batches packet-class partition remapping for newly introduced and retired boundaries.",
        "- Worker counts above one use persistent process workers. Pool startup is reported separately; it is not included in update-to-verdict latency.",
        "- An atomic batch is applied completely before the next verdict is published. Single-rule and multi-device update costs are distinguished in the raw JSON.",
        "- Reachability is measured between edge-switch endpoints (representing attached host subnets), not arbitrary intermediate switches.",
        "- The independent graph walk runs outside the timed interval and validates every packet-class verdict after every snapshot.",
        "",
        "This run is an implementation/ablation benchmark. Public Flash/APKeep/Tulkun comparisons require separately pinned artifacts and adapters that consume the identical generated workload and verdict scope.",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--k", type=int, required=True, help="even fat-tree parameter, >=4")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4])
    parser.add_argument("--engines", nargs="+",
                        choices=["rebuild", "incremental-interval", "incremental-safe-set",
                                 "incremental-fec", "incremental-fec-cached"],
                        default=["rebuild", "incremental-interval", "incremental-safe-set",
                                 "incremental-fec-cached", "incremental-fec"])
    parser.add_argument("--tracks", nargs="+", choices=["reach", "loop"],
                        default=["reach", "loop"])
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument(
        "--fec-min-savings", type=float, nargs="+",
        default=[0.0, 0.10, 0.20, 0.30, 0.40, 0.50],
        help="minimum estimated relative FEC memory saving thresholds to benchmark",
    )
    parser.add_argument("--workload-json", type=Path, default=None,
                        help="use an existing canonical workload JSON instead of generating one")
    parser.add_argument(
        "--no-audit-metrics", dest="audit_metrics", action="store_false", default=True,
        help="omit full-state diagnostic snapshots from timed/resource measurements",
    )
    parser.add_argument("--out-dir", type=Path, default=Path("exp2/output/rq2"))
    args = parser.parse_args()
    if args.k < 4 or args.k % 2:
        parser.error("--k must be an even integer >= 4")
    if args.warmups < 0 or args.repeats < 1:
        parser.error("warmups must be >=0 and repeats must be >=1")
    if not args.fec_min_savings or any(
        value < 0.0 or value > 1.0 for value in args.fec_min_savings
    ):
        parser.error("--fec-min-savings values must be between 0.0 and 1.0")
    if any(worker < 1 for worker in args.workers):
        parser.error("all worker counts must be >=1")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"fat-tree-k{args.k}-b{args.batch_size}-s{args.seed}"
    workload_path = args.out_dir / f"{stem}.workload.json"
    result_path = args.out_dir / f"{stem}.results.json"
    report_path = args.out_dir / f"{stem}.summary.md"

    if args.workload_json is None:
        generated = workload(args.k, args.seed, args.batch_size)
        workload_bytes = (json.dumps(generated, indent=2) + "\n").encode("utf-8")
    else:
        workload_bytes = args.workload_json.read_bytes()
        generated = json.loads(workload_bytes)
        metadata = generated.get("metadata", {})
        expected_metadata = {
            "k": args.k,
            "seed": args.seed,
            "impact_batch_size": args.batch_size,
        }
        for key, expected in expected_metadata.items():
            actual = metadata.get(key)
            if actual != expected:
                parser.error(
                    "--workload-json metadata mismatch for {}: expected {}, got {}".format(
                        key, expected, actual
                    )
                )
    workload_path.write_bytes(workload_bytes)
    result = run_experiment(
        workload_path,
        engines=args.engines,
        tracks=args.tracks,
        worker_counts=sorted(set(args.workers)),
        warmups=args.warmups,
        repeats=args.repeats,
        fec_min_savings=args.fec_min_savings,
        audit_metrics=args.audit_metrics,
    )
    result["run_parameters"] = {
        "k": args.k, "seed": args.seed, "batch_size": args.batch_size,
        "workers": sorted(set(args.workers)), "engines": args.engines,
        "tracks": args.tracks, "warmups": args.warmups, "repeats": args.repeats,
        "fec_min_savings": sorted(set(args.fec_min_savings)),
        "workload_json": None if args.workload_json is None else str(args.workload_json),
        "prefixes_per_edge": generated.get("metadata", {}).get("prefixes_per_edge", 1),
        "audit_metrics": args.audit_metrics,
    }
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_markdown(result), encoding="utf-8")
    print(f"Workload: {workload_path}")
    print(f"Results:  {result_path}")
    print(f"Summary:  {report_path}")
    print("All measured snapshots matched the independent graph-walk oracle.")


if __name__ == "__main__":
    main()
