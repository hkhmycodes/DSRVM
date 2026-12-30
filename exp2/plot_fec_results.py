#!/usr/bin/env python3
"""Generate reproducible figures and a design schematic from the isolated FEC JSON matrix.

Run from DSRVM_RQ2/exp2:
    python3 plot_fec_results.py
"""

import argparse
import csv
import json
import re
import statistics
import sys
from pathlib import Path

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
except ImportError as exc:
    raise SystemExit(
        "Plotting requires Matplotlib and NumPy. Install them with:\n"
        "  python3 -m pip install -r requirements-plot.txt"
    ) from exc


TOPOLOGIES = (4, 8, 16)
TRACKS = ("loop", "reach")
CONFIGS = ("cached", "threshold-0.20")
EXPECTED_WARMUPS = 1
EXPECTED_REPEATS = 5
EXPECTED_UPDATES = 30


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-dir", type=Path,
                        default=Path("output/fec-direct-successor-isolated"))
    parser.add_argument("--previous-dir", type=Path,
                        default=Path("output/fec-hybrid-isolated"))
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--formats", default="png,pdf,svg")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--seeds", default="1,2,3,4,5")
    return parser.parse_args()


def read_json(path):
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Could not read {}: {}".format(path, exc)) from exc


def load_matrix(root, seeds, configs, label):
    records = {}
    pattern = re.compile(r"k(\d+)-s(\d+)$")
    for path in sorted(root.glob("k*-s*/*/*/*.results.json")):
        relative = path.relative_to(root)
        if len(relative.parts) != 4:
            continue
        match = pattern.fullmatch(relative.parts[0])
        if not match:
            continue
        k, seed = int(match.group(1)), int(match.group(2))
        track, config = relative.parts[1], relative.parts[2]
        if k not in TOPOLOGIES or seed not in seeds or track not in TRACKS or config not in configs:
            continue

        document = read_json(path)
        result_list = document.get("results")
        if not isinstance(result_list, list) or len(result_list) != 1:
            raise ValueError("{} must contain exactly one result row".format(path))
        row = result_list[0]
        key = (k, seed, track, config)
        if key in records:
            raise ValueError("Duplicate {} result: {}".format(label, path))
        if row.get("track") != track:
            raise ValueError("Track mismatch in {}".format(path))
        expected_engine = "incremental-fec-cached" if config == "cached" else "incremental-fec"
        if row.get("engine") != expected_engine:
            raise ValueError("Unexpected engine in {}: {}".format(path, row.get("engine")))
        if row.get("warmups") != EXPECTED_WARMUPS or row.get("repeats") != EXPECTED_REPEATS:
            raise ValueError("Unexpected warmup/repeat protocol in {}".format(path))
        if row.get("update_to_verdict_ms", {}).get("count") != EXPECTED_UPDATES:
            raise ValueError("Expected 30 update observations in {}".format(path))
        if not isinstance(document.get("workload_sha256"), str):
            raise ValueError("Missing workload SHA-256 in {}".format(path))
        if not isinstance(row.get("verdicts"), list):
            raise ValueError("Missing verdict array in {}".format(path))
        records[key] = {"path": path, "document": document, "row": row}
    return records


def validate_new_matrix(records, seeds):
    expected = {
        (k, seed, track, config)
        for k in TOPOLOGIES for seed in seeds
        for track in TRACKS for config in CONFIGS
    }
    missing = sorted(expected - set(records))
    extra = sorted(set(records) - expected)
    if missing or extra:
        raise ValueError("Matrix incomplete. Missing: {}. Unexpected: {}.".format(missing, extra))

    pairs_checked = 0
    for k in TOPOLOGIES:
        for seed in seeds:
            for track in TRACKS:
                cached = records[(k, seed, track, "cached")]
                hybrid = records[(k, seed, track, "threshold-0.20")]
                if cached["document"]["workload_sha256"] != hybrid["document"]["workload_sha256"]:
                    raise ValueError("Workload hash mismatch: k{} seed {} {}".format(k, seed, track))
                if cached["row"]["verdicts"] != hybrid["row"]["verdicts"]:
                    raise ValueError("Forwarding verdict mismatch: k{} seed {} {}".format(k, seed, track))
                pairs_checked += 1
    return len(records), pairs_checked


def numeric_metric(row, field, statistic):
    value = row.get(field, {}).get(statistic)
    if not isinstance(value, (int, float)):
        raise ValueError("Missing numeric metric {}.{}".format(field, statistic))
    return float(value)


def mean(values):
    return statistics.mean(values) if values else float("nan")


def per_record_metrics(record):
    row = record["row"]
    snapshots = row.get("fec_statistics_by_snapshot") or []
    if not snapshots:
        raise ValueError("No FEC snapshot statistics in {}".format(record["path"]))
    memory_kib = row.get("peak_process_tree_rss_kib_sampled")
    if not isinstance(memory_kib, (int, float)):
        raise ValueError("Missing process-tree RSS in {}".format(record["path"]))
    return {
        "median_ms": numeric_metric(row, "update_to_verdict_ms", "median"),
        "p95_ms": numeric_metric(row, "update_to_verdict_ms", "p95"),
        "p99_ms": numeric_metric(row, "update_to_verdict_ms", "p99"),
        "maintenance_ms": numeric_metric(row, "update_maintenance_ms", "median"),
        "verification_ms": numeric_metric(row, "update_verification_ms", "median"),
        "initial_construction_ms": numeric_metric(row, "initial_construction_ms", "median"),
        "initial_verification_ms": numeric_metric(row, "initial_verification_ms", "median"),
        "rss_mib": float(memory_kib) / 1024.0,
        "structure_kib": mean([float(s["fec_structure_bytes"]) for s in snapshots]) / 1024.0,
        "fec_groups": mean([float(s.get("fec_group_count", 0)) for s in snapshots]),
        "fallback_devices": mean([float(s.get("fec_fallback_device_count", 0)) for s in snapshots]),
    }


def aggregate(records, seeds, configs):
    output = {}
    seed_rows = []
    for k in TOPOLOGIES:
        for track in TRACKS:
            for config in configs:
                values_by_seed = []
                for seed in seeds:
                    record = records.get((k, seed, track, config))
                    if record is None:
                        continue
                    values = per_record_metrics(record)
                    values_by_seed.append(values)
                    seed_rows.append({
                        "k": k, "track": track, "configuration": config,
                        "seed": seed, **values,
                    })
                if values_by_seed:
                    metrics = tuple(values_by_seed[0].keys())
                    output[(k, track, config)] = {
                        metric: mean([item[metric] for item in values_by_seed])
                        for metric in metrics
                    }
                    output[(k, track, config)]["seed_count"] = len(values_by_seed)
    return output, seed_rows


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def configure_plotting():
    plt.rcParams.update({
        "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
        "legend.fontsize": 8, "figure.titlesize": 12,
        "savefig.bbox": "tight", "axes.grid": True, "grid.alpha": 0.25,
    })


def save_figure(fig, out_dir, stem, formats, dpi):
    out_dir.mkdir(parents=True, exist_ok=True)
    for output_format in formats:
        destination = out_dir / "{}.{}".format(stem, output_format)
        fig.savefig(destination, format=output_format,
                    dpi=dpi if output_format == "png" else None)
        print("Wrote {}".format(destination))
    plt.close(fig)


def plot_median_latency(agg, out_dir, formats, dpi):
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8))
    x = np.arange(len(TOPOLOGIES))
    width = 0.34
    for ax, track in zip(axes, TRACKS):
        cached = [agg[(k, track, "cached")]["median_ms"] for k in TOPOLOGIES]
        hybrid = [agg[(k, track, "threshold-0.20")]["median_ms"] for k in TOPOLOGIES]
        first = ax.bar(x - width / 2, cached, width, label="Cached baseline")
        second = ax.bar(x + width / 2, hybrid, width, label="Hybrid FEC (0.20)")
        ax.set_title("Reachability" if track == "reach" else "Loop detection")
        ax.set_xlabel("Fat-tree parameter k")
        ax.set_ylabel("Median update-to-verdict latency (ms)")
        ax.set_xticks(x, ["k={}".format(k) for k in TOPOLOGIES])
        ax.set_yscale("log")
        ax.bar_label(first, fmt="%.3g", padding=2, fontsize=7)
        ax.bar_label(second, fmt="%.3g", padding=2, fontsize=7)
        ax.legend(frameon=False)
    fig.suptitle("Median update latency: cached baseline vs direct-successor hybrid")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_update_latency_median", formats, dpi)


def plot_latency_changes(agg, out_dir, formats, dpi):
    labels = ["k{} {}".format(k, track) for k in TOPOLOGIES for track in TRACKS]
    metrics = ("median_ms", "p95_ms", "p99_ms")
    names = ("Median", "P95", "P99")
    values = {metric: [] for metric in metrics}
    for k in TOPOLOGIES:
        for track in TRACKS:
            base = agg[(k, track, "cached")]
            hybrid = agg[(k, track, "threshold-0.20")]
            for metric in metrics:
                values[metric].append(100.0 * (hybrid[metric] / base[metric] - 1.0))

    fig, ax = plt.subplots(figsize=(9.4, 4.5))
    y = np.arange(len(labels))
    height = 0.23
    for metric, name, offset in zip(metrics, names, (-height, 0, height)):
        bars = ax.barh(y + offset, values[metric], height, label=name)
        ax.bar_label(bars, fmt="%+.1f%%", padding=3, fontsize=7)
    ax.axvline(0, linewidth=1)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel("Hybrid change relative to cached baseline (%)")
    ax.set_title("Latency change by topology, track, and percentile")
    ax.legend(frameon=False, ncol=3, loc="lower right")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_latency_change_percent", formats, dpi)


def plot_memory(agg, out_dir, formats, dpi):
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.9))
    x = np.arange(len(TOPOLOGIES))
    width = 0.34
    chart_specs = (
        (axes[0], "structure_kib", "FEC structure (KiB)", "Measured FEC structure"),
        (axes[1], "rss_mib", "Peak process-tree RSS (MiB)", "Peak process-tree RSS"),
    )
    for ax, metric, ylabel, title in chart_specs:
        cached = [mean([agg[(k, t, "cached")][metric] for t in TRACKS]) for k in TOPOLOGIES]
        hybrid = [mean([agg[(k, t, "threshold-0.20")][metric] for t in TRACKS]) for k in TOPOLOGIES]
        first = ax.bar(x - width / 2, cached, width, label="Cached baseline")
        second = ax.bar(x + width / 2, hybrid, width, label="Hybrid FEC (0.20)")
        ax.set_title(title)
        ax.set_xlabel("Fat-tree parameter k")
        ax.set_ylabel(ylabel)
        ax.set_xticks(x, ["k={}".format(k) for k in TOPOLOGIES])
        ax.bar_label(first, fmt="%.3g", padding=2, fontsize=7)
        ax.bar_label(second, fmt="%.3g", padding=2, fontsize=7)
        ax.legend(frameon=False)
    fig.suptitle("FEC representation size and total process memory are distinct")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_memory_structure_and_rss", formats, dpi)


def plot_phases(agg, out_dir, formats, dpi):
    fig, axes = plt.subplots(2, 3, figsize=(11.0, 6.2))
    for r, track in enumerate(TRACKS):
        for c, k in enumerate(TOPOLOGIES):
            ax = axes[r, c]
            vals, labels = [], []
            for config, config_label in (("cached", "Cached"), ("threshold-0.20", "Hybrid")):
                item = agg[(k, track, config)]
                vals.extend([item["maintenance_ms"], item["verification_ms"]])
                labels.extend([config_label + "\nmaintenance", config_label + "\nverification"])
            bars = ax.bar(np.arange(4), vals)
            ax.set_xticks(np.arange(4), labels, fontsize=7)
            ax.set_yscale("log")
            ax.set_title("k={} — {}".format(k, track))
            ax.set_ylabel("Median phase time (ms)")
            ax.bar_label(bars, fmt="%.3g", padding=2, fontsize=6)
    fig.suptitle("Update-time phase breakdown: maintenance vs verification")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_update_phase_breakdown", formats, dpi)


def plot_seed_variation(seed_rows, out_dir, formats, dpi):
    fig, axes = plt.subplots(2, 3, figsize=(10.8, 6.2))
    for r, track in enumerate(TRACKS):
        for c, k in enumerate(TOPOLOGIES):
            ax = axes[r, c]
            for config, label in (("cached", "Cached baseline"), ("threshold-0.20", "Hybrid FEC (0.20)")):
                selected = sorted(
                    [item for item in seed_rows if item["k"] == k and item["track"] == track
                     and item["configuration"] == config],
                    key=lambda item: item["seed"],
                )
                ax.plot([item["seed"] for item in selected],
                        [item["median_ms"] for item in selected],
                        marker="o", linewidth=1.2, label=label)
            ax.set_title("k={} — {}".format(k, track))
            ax.set_xlabel("Independent workload seed")
            ax.set_ylabel("Median update latency (ms)")
            ax.set_xticks([1, 2, 3, 4, 5])
            ax.set_yscale("log")
            ax.legend(frameon=False, fontsize=7)
    fig.suptitle("Per-seed median latency (30 update observations per seed/configuration)")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_per_seed_latency", formats, dpi)


def plot_previous_hybrid(new_agg, old_agg, out_dir, formats, dpi):
    labels = ["k{} {}".format(k, track) for k in TOPOLOGIES for track in TRACKS]
    fig, axes = plt.subplots(1, 2, figsize=(9.5, 4.1), sharey=True)
    for ax, metric, title in (
        (axes[0], "median_ms", "Median update latency"),
        (axes[1], "p95_ms", "P95 update latency"),
    ):
        deltas = []
        for k in TOPOLOGIES:
            for track in TRACKS:
                old = old_agg[(k, track, "previous-hybrid")][metric]
                new = new_agg[(k, track, "threshold-0.20")][metric]
                deltas.append(100.0 * (new / old - 1.0))
        bars = ax.barh(np.arange(len(labels)), deltas)
        ax.bar_label(bars, fmt="%+.1f%%", padding=3, fontsize=7)
        ax.axvline(0, linewidth=1)
        ax.set_yticks(np.arange(len(labels)), labels)
        ax.invert_yaxis()
        ax.set_title(title)
        ax.set_xlabel("New vs previous hybrid (%)")
    fig.suptitle("Effect of direct-successor optimization (negative is faster)")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_direct_successor_vs_previous_hybrid", formats, dpi)


def plot_aggregation_coverage(agg, out_dir, formats, dpi):
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.8))
    x = np.arange(len(TOPOLOGIES))
    groups = [mean([agg[(k, t, "threshold-0.20")]["fec_groups"] for t in TRACKS])
              for k in TOPOLOGIES]
    fallback = [mean([agg[(k, t, "threshold-0.20")]["fallback_devices"] for t in TRACKS])
                for k in TOPOLOGIES]
    bars = axes[0].bar(x, groups)
    axes[0].set_title("Average aggregated FEC groups")
    axes[0].set_ylabel("Groups per snapshot")
    axes[0].set_xticks(x, ["k={}".format(k) for k in TOPOLOGIES])
    axes[0].bar_label(bars, fmt="%.1f", padding=2, fontsize=7)
    bars = axes[1].bar(x, fallback)
    axes[1].set_title("Average fallback devices")
    axes[1].set_ylabel("Devices per snapshot")
    axes[1].set_xticks(x, ["k={}".format(k) for k in TOPOLOGIES])
    axes[1].bar_label(bars, fmt="%.1f", padding=2, fontsize=7)
    fig.suptitle("Observed aggregation and fallback coverage in the hybrid")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_aggregation_coverage", formats, dpi)


def plot_architecture(out_dir, formats, dpi):
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

    fig, ax = plt.subplots(figsize=(12.0, 7.2))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 8)
    ax.axis("off")

    def box(x, y, width, height, title, body, fontsize=8.5):
        patch = FancyBboxPatch((x, y), width, height,
                               boxstyle="round,pad=0.08,rounding_size=0.12",
                               linewidth=1.1, facecolor="white")
        ax.add_patch(patch)
        ax.text(x + width / 2, y + height * 0.68, title,
                ha="center", va="center", fontsize=fontsize, fontweight="bold")
        ax.text(x + width / 2, y + height * 0.32, body,
                ha="center", va="center", fontsize=fontsize - 1.0)
    
    def arrow(start, end, label=None):
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>",
                                     mutation_scale=12, linewidth=1.0))
        if label:
            ax.text((start[0] + end[0]) / 2, (start[1] + end[1]) / 2 + 0.13,
                    label, ha="center", va="bottom", fontsize=7)

    box(3.7, 6.55, 4.6, 1.0, "Forwarding model",
        "device × packet class → one next hop", 10)
    box(0.5, 4.75, 4.8, 1.15, "Packed FEC representation",
        "target-labelled class masks\npacked successor index")
    box(6.7, 4.75, 4.8, 1.15, "Compact fallback representation",
        "per-device action-code vector\nwhen aggregation saving is insufficient")
    box(3.6, 3.05, 4.8, 1.05, "Direct class-successor index",
        "flat typed array; O(1) lookup by (device, class)")
    box(0.5, 1.25, 4.8, 1.15, "Incremental update maintenance",
        "update changed next hops\nretain old and new class dependencies")
    box(6.7, 1.25, 4.8, 1.15, "Incremental verification",
        "safe-source closure → reachability or loop cache")
    arrow((5.2, 6.55), (2.9, 5.92), "eligible groups")
    arrow((6.8, 6.55), (9.0, 5.92), "fallback")
    arrow((2.9, 4.75), (5.0, 4.12))
    arrow((9.0, 4.75), (7.0, 4.12))
    arrow((5.0, 3.05), (2.9, 2.42))
    arrow((7.0, 3.05), (9.0, 2.42))
    arrow((5.3, 1.82), (6.4, 1.82), "affected sources")
    ax.text(6, 0.45,
            "Conceptual view: single-next-hop, destination-prefix, unchanged-header fragment",
            ha="center", va="center", fontsize=8, style="italic")
    fig.suptitle("Hybrid FEC storage and direct-successor update path")
    fig.tight_layout()
    save_figure(fig, out_dir, "fec_hybrid_direct_successor_architecture", formats, dpi)


def aggregate_csv_rows(agg):
    rows = []
    for k in TOPOLOGIES:
        for track in TRACKS:
            base = agg[(k, track, "cached")]
            for config in CONFIGS:
                data = agg[(k, track, config)]
                rows.append({
                    "k": k, "track": track, "configuration": config,
                    "seeds": data["seed_count"],
                    "update_median_ms": data["median_ms"],
                    "update_p95_ms": data["p95_ms"],
                    "update_p99_ms": data["p99_ms"],
                    "update_maintenance_median_ms": data["maintenance_ms"],
                    "update_verification_median_ms": data["verification_ms"],
                    "initial_construction_median_ms": data["initial_construction_ms"],
                    "initial_verification_median_ms": data["initial_verification_ms"],
                    "peak_process_tree_rss_mib": data["rss_mib"],
                    "fec_structure_kib": data["structure_kib"],
                    "fec_groups_average": data["fec_groups"],
                    "fallback_devices_average": data["fallback_devices"],
                    "median_change_vs_cached_pct": (
                        0.0 if config == "cached"
                        else 100.0 * (data["median_ms"] / base["median_ms"] - 1.0)
                    ),
                    "p95_change_vs_cached_pct": (
                        0.0 if config == "cached"
                        else 100.0 * (data["p95_ms"] / base["p95_ms"] - 1.0)
                    ),
                    "p99_change_vs_cached_pct": (
                        0.0 if config == "cached"
                        else 100.0 * (data["p99_ms"] / base["p99_ms"] - 1.0)
                    ),
                    "structure_reduction_vs_cached_pct": (
                        0.0 if config == "cached"
                        else 100.0 * (1.0 - data["structure_kib"] / base["structure_kib"])
                    ),
                })
    return rows


def main():
    args = parse_args()
    seeds = tuple(int(value.strip()) for value in args.seeds.split(",") if value.strip())
    if not seeds or len(set(seeds)) != len(seeds):
        raise SystemExit("--seeds must contain unique integer seed IDs")
    formats = tuple(value.strip().lower() for value in args.formats.split(",") if value.strip())
    if not formats or any(value not in ("png", "pdf", "svg") for value in formats):
        raise SystemExit("--formats supports png,pdf,svg")
    if args.dpi < 100:
        raise SystemExit("--dpi should be at least 100")
    if not args.matrix_dir.is_dir():
        raise SystemExit("Matrix directory does not exist: {}".format(args.matrix_dir))
    out_dir = args.out_dir or (args.matrix_dir / "figures")
    configure_plotting()

    records = load_matrix(args.matrix_dir, seeds, CONFIGS, "new matrix")
    file_count, pair_count = validate_new_matrix(records, seeds)
    print("Validated {} result files and {} matched cached/hybrid pairs.".format(
        file_count, pair_count))

    agg, seed_rows = aggregate(records, seeds, CONFIGS)
    write_csv(out_dir / "fec_aggregate_metrics.csv", aggregate_csv_rows(agg))
    write_csv(out_dir / "fec_seed_metrics.csv", seed_rows)

    plot_median_latency(agg, out_dir, formats, args.dpi)
    plot_latency_changes(agg, out_dir, formats, args.dpi)
    plot_memory(agg, out_dir, formats, args.dpi)
    plot_phases(agg, out_dir, formats, args.dpi)
    plot_seed_variation(seed_rows, out_dir, formats, args.dpi)
    plot_aggregation_coverage(agg, out_dir, formats, args.dpi)
    plot_architecture(out_dir, formats, args.dpi)

    previous_ok = False
    if args.previous_dir.is_dir():
        try:
            previous_records = load_matrix(
                args.previous_dir, seeds, ("cached", "threshold-0.2"), "previous matrix")
            remapped = {
                (k, seed, track,
                 "previous-hybrid" if config == "threshold-0.2" else "cached"): value
                for (k, seed, track, config), value in previous_records.items()
            }
            old_agg, _ = aggregate(remapped, seeds, ("cached", "previous-hybrid"))
            hashes_match = all(
                records[(k, seed, track, "threshold-0.20")]["document"]["workload_sha256"]
                == previous_records[(k, seed, track, "threshold-0.2")]["document"]["workload_sha256"]
                for k in TOPOLOGIES for seed in seeds for track in TRACKS
                if (k, seed, track, "threshold-0.2") in previous_records
            )
            old_complete = all(
                (k, track, "previous-hybrid") in old_agg
                for k in TOPOLOGIES for track in TRACKS
            )
            if hashes_match and old_complete:
                plot_previous_hybrid(agg, old_agg, out_dir, formats, args.dpi)
                previous_ok = True
            else:
                print("NOTE: previous-hybrid comparison skipped: incomplete matrix or workload hashes differ.")
        except (ValueError, KeyError) as exc:
            print("NOTE: previous-hybrid comparison skipped: {}".format(exc))
    else:
        print("NOTE: previous matrix not found; skipping previous-hybrid comparison.")

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "README.md").write_text(
        "# Generated FEC figures\n\n"
        "Generated by DSRVM_RQ2/exp2/plot_fec_results.py from the raw JSON matrix. "
        "Run the script again to reproduce these outputs.\n\n"
        "CSV files retain aggregate and per-seed values used by the figures. "
        "Latency change is relative to the cached baseline; negative means faster. "
        "FEC structure bytes exclude interpreter/runtime and verification-cache memory, "
        "so they must not be described as total process-memory savings.\n\n"
        "The architecture figure is conceptual and describes the measured "
        "single-next-hop, unchanged-header forwarding fragment.\n",
        encoding="utf-8",
    )
    print("Wrote figures, CSV files, and README to {}".format(out_dir))
    if previous_ok:
        print("Previous-hybrid comparison included.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        sys.exit(2)
