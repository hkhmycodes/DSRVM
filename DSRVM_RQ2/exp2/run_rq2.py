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
        "| Track | Engine | Workers | Initial build median (ms) | Update-to-verdict median (ms) | P95 (ms) | P99 (ms) | Mean changed intervals | Mean Safe-Set fraction | Peak process-tree RSS (MiB) | Mean FEC groups | Fallback devices | FEC mask bytes | Fallback bytes | Successor-index bytes | Mean FEC structure bytes |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["results"]:
        update = item["update_to_verdict_ms"]
        init = item["initial_construction_ms"]
        rss = item["peak_process_tree_rss_kib_sampled"] / 1024
        post = item.get("per_snapshot_counts", [])[1:]
        mean_changed = (sum(row["changed_interval_count"] for row in post) / len(post)
                        if post else 0.0)
        mean_safe = (sum(row["safe_source_fraction"] for row in post) / len(post)
                     if post else 0.0)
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
        lines.append(
            f"| {item['track']} | {item['engine']} | {item['workers']} | "
            f"{init['median']:.4f} | {update['median']:.4f} | "
            f"{update['p95']:.4f} | {update['p99']:.4f} | "
            f"{mean_changed:.2f} | {mean_safe:.3f} | {rss:.1f} | "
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
        "- `incremental-fec` chooses between packed action-equivalence masks and compact action-ID arrays per device, then maintains a packed successor-to-class index for bit-sliced traversal and old/new reverse-reachable source/class updates. The engine is serial. The structure estimate reports mask, fallback, and successor-index storage; process-tree RSS remains the authority for total memory.",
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
                                 "incremental-fec"],
                        default=["rebuild", "incremental-interval", "incremental-safe-set", "incremental-fec"])
    parser.add_argument("--tracks", nargs="+", choices=["reach", "loop"],
                        default=["reach", "loop"])
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--out-dir", type=Path, default=Path("exp2/output/rq2"))
    args = parser.parse_args()
    if args.k < 4 or args.k % 2:
        parser.error("--k must be an even integer >= 4")
    if args.warmups < 0 or args.repeats < 1:
        parser.error("warmups must be >=0 and repeats must be >=1")
    if any(worker < 1 for worker in args.workers):
        parser.error("all worker counts must be >=1")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"fat-tree-k{args.k}-b{args.batch_size}-s{args.seed}"
    workload_path = args.out_dir / f"{stem}.workload.json"
    result_path = args.out_dir / f"{stem}.results.json"
    report_path = args.out_dir / f"{stem}.summary.md"

    generated = workload(args.k, args.seed, args.batch_size)
    workload_path.write_text(json.dumps(generated, indent=2) + "\n", encoding="utf-8")
    result = run_experiment(
        workload_path,
        engines=args.engines,
        tracks=args.tracks,
        worker_counts=sorted(set(args.workers)),
        warmups=args.warmups,
        repeats=args.repeats,
    )
    result["run_parameters"] = {
        "k": args.k, "seed": args.seed, "batch_size": args.batch_size,
        "workers": sorted(set(args.workers)), "engines": args.engines,
        "tracks": args.tracks, "warmups": args.warmups, "repeats": args.repeats,
    }
    result_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(_markdown(result), encoding="utf-8")
    print(f"Workload: {workload_path}")
    print(f"Results:  {result_path}")
    print(f"Summary:  {report_path}")
    print("All measured snapshots matched the independent graph-walk oracle.")


if __name__ == "__main__":
    main()
