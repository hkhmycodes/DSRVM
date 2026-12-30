#!/usr/bin/env python3
"""Compare fresh-process FEC matrix outputs using seed-matched medians."""

import argparse
import json
from pathlib import Path
import statistics


def mean(values):
    return sum(values) / len(values) if values else 0.0


def load_rows(root):
    rows = []
    for path in sorted(root.glob("k*-s*/*/*/*.results.json")):
        with path.open("r", encoding="utf-8") as stream:
            result = json.load(stream)
        topology = result.get("topology", {})
        k = int(topology["k"])
        seed = int(topology["seed"])
        entries = result.get("results", [])
        if len(entries) != 1:
            raise ValueError(
                f"{path}: expected exactly one engine/track result, found {len(entries)}"
            )
        item = entries[0]
        fec_stats = item.get("fec_statistics_by_snapshot", [])
        structure_values = [
            float(snapshot.get("fec_structure_bytes", 0))
            for snapshot in fec_stats
        ]
        rows.append({
            "path": str(path),
            "k": k,
            "seed": seed,
            "track": item["track"],
            "engine": item["engine"],
            "threshold": (
                None if item.get("fec_min_saving") is None
                else float(item["fec_min_saving"])
            ),
            "update_median_ms": float(item["update_to_verdict_ms"]["median"]),
            "update_p95_ms": float(item["update_to_verdict_ms"]["p95"]),
            "update_p99_ms": float(item["update_to_verdict_ms"]["p99"]),
            "rss_mib": float(item.get("peak_process_tree_rss_kib_sampled", 0)) / 1024.0,
            "structure_bytes": mean(structure_values),
        })
    if not rows:
        raise FileNotFoundError(
            f"No isolated result files found below {root}; expected "
            "k*-s*/<track>/<configuration>/*.results.json"
        )
    return rows


def render(rows, expected_seeds):
    groups = {}
    for row in rows:
        key = (row["k"], row["track"], row["engine"], row["threshold"])
        groups.setdefault(key, []).append(row)

    baselines = {}
    for key, values in groups.items():
        k, track, engine, threshold = key
        if engine == "incremental-fec-cached":
            baselines[(k, track)] = values

    lines = [
        "# Isolated FEC benchmark comparison",
        "",
        "Each row is from an independent Python process. Latencies are averaged "
        "across the seed-specific medians; P95/P99 and RSS are averaged across "
        "the corresponding seed runs. Structure bytes are averaged across "
        "snapshots and seeds.",
        "",
        f"Expected independent seeds per configuration: {expected_seeds}.",
        "",
        "| k | Track | Configuration | Seeds | Update median (ms) | Median change | P95 (ms) | P95 change | P99 (ms) | Peak RSS (MiB) | Structure (KiB) | Structure reduction |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    def sort_key(item):
        k, track, engine, threshold = item
        if engine == "incremental-fec-cached":
            return (k, track, -1.0)
        return (k, track, threshold if threshold is not None else 99.0)

    for key in sorted(groups, key=sort_key):
        k, track, engine, threshold = key
        values = groups[key]
        label = (
            "cached baseline" if engine == "incremental-fec-cached"
            else f"FEC threshold {threshold:.2f}"
        )
        base = baselines.get((k, track), [])
        median_value = mean([v["update_median_ms"] for v in values])
        p95_value = mean([v["update_p95_ms"] for v in values])
        p99_value = mean([v["update_p99_ms"] for v in values])
        rss_value = mean([v["rss_mib"] for v in values])
        structure_value = mean([v["structure_bytes"] for v in values])
        if engine == "incremental-fec-cached" or not base:
            median_change = p95_change = structure_reduction = None
        else:
            base_median = mean([v["update_median_ms"] for v in base])
            base_p95 = mean([v["update_p95_ms"] for v in base])
            base_structure = mean([v["structure_bytes"] for v in base])
            median_change = (median_value / base_median - 1.0) * 100.0
            p95_change = (p95_value / base_p95 - 1.0) * 100.0
            structure_reduction = (1.0 - structure_value / base_structure) * 100.0
        fmt = lambda value: "—" if value is None else f"{value:+.1f}%"
        lines.append(
            f"| {k} | {track} | {label} | {len(values)} | "
            f"{median_value:.3f} | {fmt(median_change)} | "
            f"{p95_value:.3f} | {fmt(p95_change)} | {p99_value:.3f} | "
            f"{rss_value:.1f} | {structure_value / 1024.0:.1f} | "
            f"{fmt(structure_reduction)} |"
        )

    incomplete = [
        (key, len(values)) for key, values in groups.items()
        if len({row["seed"] for row in values}) != expected_seeds
    ]
    lines.extend(["", "## Completeness", ""])
    if incomplete:
        lines.append("Some configurations do not contain the expected number of unique seeds:")
        for key, count in incomplete:
            lines.append(f"- {key}: {count} result rows.")
    else:
        lines.append("All configurations contain the expected number of independent seeds.")
    lines.extend([
        "",
        "## Interpretation",
        "",
        "- Compare each FEC threshold only with the cached baseline at the same topology and track.",
        "- Fresh-process RSS is configuration-specific and does not inherit retained allocations from a preceding threshold or track.",
        "- FEC structure bytes exclude interpreter/runtime and verification-cache memory.",
        "- A threshold is suitable only when memory reduction and both median and tail latency are acceptable.",
        "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("output/fec-hybrid-isolated"))
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--expected-seeds", type=int, default=5)
    args = parser.parse_args()
    rows = load_rows(args.input_dir)
    report = render(rows, args.expected_seeds)
    output = args.output or args.input_dir / "COMPARISON.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Read {len(rows)} isolated configuration results.")
    print(f"Comparison: {output}")


if __name__ == "__main__":
    main()
