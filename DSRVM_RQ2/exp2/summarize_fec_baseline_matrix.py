#!/usr/bin/env python3
"""Validate and summarize the matched RQ2 baseline matrix."""

import argparse
import csv
import json
import statistics
from pathlib import Path

ENGINES = (
    "rebuild",
    "incremental-interval",
    "incremental-safe-set",
    "incremental-fec-cached",
    "incremental-fec",
)
PRIMARY = "incremental-safe-set"
PROPOSED = "incremental-fec"


def mean(values):
    values = list(values)
    return statistics.mean(values) if values else None


def load_matrix(root):
    records = {}
    for path in sorted(root.glob("k*-s*/*/*/*.results.json")):
        obj = json.loads(path.read_text(encoding="utf-8"))
        top = obj["topology"]
        if len(obj.get("results", [])) != 1:
            raise ValueError("{}: expected one engine/track result".format(path))
        item = obj["results"][0]
        key = (int(top["k"]), int(top["seed"]), item["track"], item["engine"])
        if key in records:
            raise ValueError("duplicate result {} at {}".format(key, path))
        if item.get("workers") != 1:
            raise ValueError("{}: all runs must use one worker".format(path))
        if int(item.get("warmups", -1)) != 1:
            raise ValueError("{}: expected one warm-up".format(path))
        records[key] = {"path": path, "obj": obj, "item": item}
    if not records:
        raise FileNotFoundError("no result files found below {}".format(root))
    return records


def validate(records, expected_seeds):
    ks = sorted({key[0] for key in records})
    seeds = sorted({key[1] for key in records})
    tracks = sorted({key[2] for key in records})
    if len(seeds) != expected_seeds:
        raise ValueError("expected {} seeds, found {}".format(expected_seeds, seeds))
    expected = {
        (k, seed, track, engine)
        for k in ks for seed in seeds for track in tracks for engine in ENGINES
    }
    missing = sorted(expected - set(records))
    extra = sorted(set(records) - expected)
    if missing or extra:
        raise ValueError("matrix incomplete; missing={}, extra={}".format(missing[:8], extra[:8]))

    checked = 0
    hashes = {}
    for k in ks:
        for seed in seeds:
            track_hashes = set()
            for track in tracks:
                reference = records[(k, seed, track, PROPOSED)]["obj"]
                track_hashes.add(reference["workload_sha256"])
                expected_verdicts = reference["results"][0]["verdicts"]
                expected_updates = 6 * int(reference["results"][0]["repeats"])
                for engine in ENGINES:
                    record = records[(k, seed, track, engine)]
                    item = record["item"]
                    if record["obj"]["workload_sha256"] != reference["workload_sha256"]:
                        raise ValueError("workload SHA mismatch: {}".format((k, seed, track, engine)))
                    if item["verdicts"] != expected_verdicts:
                        raise ValueError("snapshot verdict mismatch: {}".format((k, seed, track, engine)))
                    if item["update_to_verdict_ms"]["count"] != expected_updates:
                        raise ValueError("{}: unexpected update sample count".format(record["path"]))
                    checked += 1
            if len(track_hashes) != 1:
                raise ValueError("reach and loop do not share byte-identical workload: k={}, seed={}".format(k, seed))
            hashes[(k, seed)] = next(iter(track_hashes))
    return ks, seeds, tracks, checked, hashes


def summarize(records, ks, seeds, tracks):
    rows = []
    for k in ks:
        for track in tracks:
            by_engine = {}
            for engine in ENGINES:
                runs = [records[(k, seed, track, engine)]["item"] for seed in seeds]
                rss = [run["peak_process_tree_rss_kib_sampled"] / 1024.0 for run in runs]
                structures, safe_fractions, fec_groups = [], [], []
                for run in runs:
                    for snap in run.get("fec_statistics_by_snapshot", []):
                        value = snap.get("fec_structure_bytes")
                        if value is not None:
                            structures.append(float(value) / 1024.0)
                        if snap.get("fec_group_count") is not None:
                            fec_groups.append(float(snap["fec_group_count"]))
                    safe_fractions.extend(
                        float(snap.get("safe_source_fraction", 0.0))
                        for snap in run.get("per_snapshot_counts", [])[1:]
                    )
                data = {
                    "k": k,
                    "track": track,
                    "engine": engine,
                    "seeds": len(runs),
                    "initial_build_ms": mean(run["initial_construction_ms"]["median"] for run in runs),
                    "initial_verify_ms": mean(run["initial_verification_ms"]["median"] for run in runs),
                    "update_median_ms": mean(run["update_to_verdict_ms"]["median"] for run in runs),
                    "update_p95_ms": mean(run["update_to_verdict_ms"]["p95"] for run in runs),
                    "update_p99_ms": mean(run["update_to_verdict_ms"]["p99"] for run in runs),
                    "peak_rss_mib": mean(rss),
                    "fec_structure_kib": mean(structures),
                    "fec_groups_per_snapshot": mean(fec_groups),
                    "safe_set_fraction": mean(safe_fractions),
                }
                by_engine[engine] = data
            baseline = by_engine[PRIMARY]
            for engine, data in by_engine.items():
                data["median_change_vs_safe_set_pct"] = 100.0 * (
                    data["update_median_ms"] / baseline["update_median_ms"] - 1.0
                )
                data["p95_change_vs_safe_set_pct"] = 100.0 * (
                    data["update_p95_ms"] / baseline["update_p95_ms"] - 1.0
                )
                data["rss_change_vs_safe_set_pct"] = 100.0 * (
                    data["peak_rss_mib"] / baseline["peak_rss_mib"] - 1.0
                )
                rows.append(data)
    return rows


def write_reports(root, rows, ks, seeds, tracks, checked, hashes):
    csv_path = root / "fec_baseline_aggregate.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    def fmt(value, digits=3):
        return "—" if value is None else format(value, ".{}f".format(digits))

    lines = [
        "# Matched FEC baseline comparison",
        "",
        "All five engines used byte-identical workload JSON for each topology and seed. Independent graph-walk verdicts matched at every snapshot. Latencies are arithmetic means of seed-level medians; P95/P99 are means of seed-level percentiles, not pooled percentiles.",
        "",
        "Primary non-FEC comparator: incremental-safe-set. The frozen incremental-fec-cached engine isolates the representation/index optimization. Rebuild and incremental-interval are context baselines.",
        "",
        "| k | Track | Engine | Seeds | Build (ms) | Initial verify (ms) | Update median (ms) | P95 (ms) | P99 (ms) | Peak RSS (MiB) | FEC structure (KiB) | Median change vs Safe-Set | P95 change vs Safe-Set | Safe-Set fraction |",
        "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            "| {k} | {track} | {engine} | {seeds} | {build} | {verify} | {median} | {p95} | {p99} | {rss} | {structure} | {dm:+.1f}% | {dp:+.1f}% | {safe} |".format(
                k=row["k"], track=row["track"], engine=row["engine"], seeds=row["seeds"],
                build=fmt(row["initial_build_ms"]), verify=fmt(row["initial_verify_ms"]),
                median=fmt(row["update_median_ms"]), p95=fmt(row["update_p95_ms"]),
                p99=fmt(row["update_p99_ms"]), rss=fmt(row["peak_rss_mib"], 2),
                structure=fmt(row["fec_structure_kib"], 1),
                dm=row["median_change_vs_safe_set_pct"], dp=row["p95_change_vs_safe_set_pct"],
                safe=fmt(row["safe_set_fraction"], 4),
            )
        )

    by_key = {(r["k"], r["track"], r["engine"]): r for r in rows}
    lines += ["", "## Where the hybrid wins", ""]
    for k in ks:
        for track in tracks:
            result = by_key[(k, track, PROPOSED)]
            median = result["median_change_vs_safe_set_pct"]
            p95 = result["p95_change_vs_safe_set_pct"]
            if median < 0 and p95 < 0:
                status = "median and P95 both improve"
            elif median < 0:
                status = "median improves, but P95 does not"
            else:
                status = "no latency win over Safe-Set"
            lines.append("- **k={}, {}:** {} (median {:+.1f}%, P95 {:+.1f}%).".format(
                k, track, status, median, p95
            ))
    lines += [
        "",
        "## Interpretation",
        "",
        "FEC grouping is most promising when packet-class multiplicity is high relative to the number of distinct local forwarding actions per device, so many classes share one successor-labelled mask. The direct successor array should particularly help repeated (device, class) next-hop lookups in loop checking and old/new dependency closure. Sparse updates are favorable when the changed Safe Set remains a small fraction of all sources.",
        "",
        "Do not infer a speedup from FEC-structure bytes alone. Compare total process-tree RSS separately. Broad update batches, high local-action diversity, small class counts, or reachability workloads dominated by broad graph traversal can erase the advantage. Prefix-multiplicity workloads deliberately stress the favorable structural regime; their measured results, not their design, determine whether the hypothesis is supported.",
        "",
        "Validated engine/track/seed comparisons: {}. Topologies: {}. Seeds: {}. Tracks: {}.".format(checked, ks, seeds, tracks),
        "Workload hashes by topology/seed: {}.".format(len(hashes)),
        "",
        "Aggregate CSV: fec_baseline_aggregate.csv.",
    ]
    (root / "COMPARISON.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Wrote {} and {}".format(root / "COMPARISON.md", csv_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--expected-seeds", type=int, default=5)
    args = parser.parse_args()
    if args.expected_seeds < 1:
        parser.error("--expected-seeds must be positive")
    records = load_matrix(args.input_dir)
    ks, seeds, tracks, checked, hashes = validate(records, args.expected_seeds)
    rows = summarize(records, ks, seeds, tracks)
    write_reports(args.input_dir, rows, ks, seeds, tracks, checked, hashes)


if __name__ == "__main__":
    main()
