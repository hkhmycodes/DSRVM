#!/usr/bin/env python3
"""Generate CSV/Markdown/LaTeX tables and dependency-free SVG plots from RQ2 JSON."""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import statistics
from pathlib import Path
from typing import Any

EXPECTED_REVISIONS = {
    "flash": "b22993080047daaa3ab8cf8b21ad665b5a10dc86",
    "apkeep": "7b71bff46f247ca623d39ccab65c03c0ec01cb6b",
}
DEFAULT_K = (4, 8, 16)
DEFAULT_SEEDS = (1, 2, 3, 4, 5)
SCRIPT_DIR = Path(__file__).resolve().parent
EXP2_DIR = SCRIPT_DIR.parent


def median(values: list[float]) -> float | None:
    clean = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    return statistics.median(clean) if clean else None


def percentile(values: list[float], pct: float) -> float | None:
    """Nearest-rank percentile, matching the benchmark runner's convention."""
    clean = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    if not clean:
        return None
    return clean[max(0, min(len(clean) - 1, math.ceil(pct / 100.0 * len(clean)) - 1))]


def summarize(values: list[float]) -> dict[str, float | int | None]:
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    return {"n": len(clean), "median": median(clean), "p95": percentile(clean, 95),
            "p99": percentile(clean, 99), "min": min(clean) if clean else None,
            "max": max(clean) if clean else None}


def engine_row(block: dict[str, Any], engine: str) -> dict[str, Any]:
    found = [row for row in block.get("results", []) if row.get("engine") == engine]
    if len(found) != 1:
        raise ValueError(f"Expected exactly one result for {engine}; found {len(found)}")
    return found[0]


def run_metric(row: dict[str, Any], key: str) -> list[float]:
    """Flatten post-initial snapshots from all DSRVM measured repetitions."""
    result = []
    for run in row.get("runs", []):
        for snap in run[1:]:
            if snap.get(key) is not None:
                result.append(float(snap[key]))
    return result


def write_csv(path: Path, rows: list[dict[str, Any]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def fmt(value: float | int | None, digits: int = 3) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def md_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> str:
    lines = [
        "| " + " | ".join(label for _, label in columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    lines.extend("| " + " | ".join(str(row.get(key, "—")) for key, _ in columns) + " |"
                 for row in rows)
    return "\n".join(lines)


def grouped_bar_svg(path: Path, title: str, subtitle: str, categories: list[str],
                    series: list[tuple[str, list[float | None]]], ylabel: str,
                    log10: bool = False, width: int = 1120, height: int = 650) -> None:
    """Create publication-friendly vector bars without Matplotlib or Pandas."""
    left, right, top, bottom = 105, width - 40, 125, height - 145
    plot_w, plot_h = right - left, bottom - top
    raw = [float(v) for _, vals in series for v in vals if v is not None and v > 0] or [1.0]
    trans = (lambda x: math.log10(max(x, 1e-12))) if log10 else (lambda x: x)
    transformed = [trans(x) for x in raw]
    ymin = math.floor(min(transformed)) if log10 else 0.0
    ymax = math.ceil(max(transformed) + 0.15) if log10 else max(transformed) * 1.18
    ymax = max(ymax, ymin + 1.0)
    scale = plot_h / (ymax - ymin)

    def ycoord(value: float) -> float:
        return bottom - (trans(value) - ymin) * scale

    colors = ["#315A7D", "#D08A35", "#5B8E70", "#8B6A9D", "#777777"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{left}" y="42" font-family="Arial,sans-serif" font-size="27" font-weight="bold">{html.escape(title)}</text>',
        f'<text x="{left}" y="76" font-family="Arial,sans-serif" font-size="15" fill="#555">{html.escape(subtitle)}</text>',
    ]
    if log10:
        ticks = list(range(int(ymin), int(ymax) + 1))
        for tick in ticks:
            yy = bottom - (tick - ymin) * scale
            parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="#ddd"/>')
            parts.append(f'<text x="{left-12}" y="{yy+5:.1f}" text-anchor="end" font-family="Arial" font-size="13">{10**tick:g}</text>')
    else:
        for i in range(6):
            value = ymax * i / 5
            yy = bottom - value * scale
            label = f"{value:.0f}" if ymax >= 100 else f"{value:.2f}"
            parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{right}" y2="{yy:.1f}" stroke="#ddd"/>')
            parts.append(f'<text x="{left-12}" y="{yy+5:.1f}" text-anchor="end" font-family="Arial" font-size="13">{label}</text>')
    parts.extend([
        f'<line x1="{left}" y1="{top}" x2="{left}" y2="{bottom}" stroke="#333" stroke-width="1.5"/>',
        f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="#333" stroke-width="1.5"/>',
        f'<text x="25" y="{(top+bottom)/2}" transform="rotate(-90 25 {(top+bottom)/2})" text-anchor="middle" font-family="Arial" font-size="15">{html.escape(ylabel)}</text>',
    ])
    ncat, nseries = max(1, len(categories)), max(1, len(series))
    group_w = plot_w / ncat
    bar_w = min(54.0, group_w * 0.72 / nseries)
    for ci, category in enumerate(categories):
        gx = left + ci * group_w
        start = gx + (group_w - bar_w * nseries) / 2
        for si, (label, vals) in enumerate(series):
            value = vals[ci] if ci < len(vals) else None
            if value is None or value <= 0:
                continue
            x = start + si * bar_w
            yy = ycoord(float(value))
            parts.append(f'<rect x="{x:.1f}" y="{yy:.1f}" width="{bar_w*0.86:.1f}" height="{max(1,bottom-yy):.1f}" fill="{colors[si%len(colors)]}"/>')
            parts.append(f'<text x="{x+bar_w*0.43:.1f}" y="{max(top-2,yy-8):.1f}" text-anchor="middle" font-family="Arial" font-size="12">{value:.3g}</text>')
        if len(categories) > 10:
            lx, ly = gx + group_w / 2, bottom + 32
            parts.append(f'<text x="{lx:.1f}" y="{ly}" transform="rotate(-42 {lx:.1f} {ly})" text-anchor="end" font-family="Arial" font-size="11">{html.escape(category)}</text>')
        else:
            parts.append(f'<text x="{gx+group_w/2:.1f}" y="{bottom+28}" text-anchor="middle" font-family="Arial" font-size="14">{html.escape(category)}</text>')
    legend_y = height - 50
    legend_w = min(plot_w, len(series) * 220)
    legend_x = left + max(0, (plot_w - legend_w) / 2)
    for si, (label, _) in enumerate(series):
        x = legend_x + si * legend_w / max(1, len(series))
        parts.append(f'<rect x="{x:.1f}" y="{legend_y-15}" width="16" height="16" fill="{colors[si%len(colors)]}"/>')
        parts.append(f'<text x="{x+23:.1f}" y="{legend_y-2}" font-family="Arial" font-size="13">{html.escape(label)}</text>')
    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def methodology_svg(path: Path) -> None:
    width, height = 1280, 650
    boxes = [
        (40, 130, 220, 120, "Canonical workload", ["Fat-tree topology", "Seeded update batches"]),
        (350, 55, 250, 145, "Atomic update track", ["DSRVM Safe-set / FEC", "Flash miniBatch + detector"]),
        (350, 300, 250, 145, "Primitive update track", ["DSRVM Safe-set / FEC", "APKeep sequential updates"]),
        (700, 55, 235, 145, "Correctness gate", ["Flash full-snapshot oracle", "Boolean loop agreement"]),
        (700, 300, 235, 145, "Scope gate", ["APKeep affected-update", "witnesses only"]),
        (1025, 165, 215, 155, "Report artifacts", ["JSON / CSV / Markdown", "LaTeX / SVG plots"]),
    ]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#444"/></marker></defs>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="40" y="42" font-family="Arial" font-size="27" font-weight="bold">External-baseline reporting workflow</text>',
        '<text x="40" y="75" font-family="Arial" font-size="15" fill="#555">Timing boundaries remain separate; validation scope is not silently widened.</text>',
    ]
    for x,y,w,h,title,lines in boxes:
        parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#f3f6f8" stroke="#49657b" stroke-width="2"/>')
        parts.append(f'<text x="{x+w/2}" y="{y+32}" text-anchor="middle" font-family="Arial" font-size="17" font-weight="bold">{html.escape(title)}</text>')
        for j,line in enumerate(lines):
            parts.append(f'<text x="{x+w/2}" y="{y+65+j*23}" text-anchor="middle" font-family="Arial" font-size="13">{html.escape(line)}</text>')
    for x1,y1,x2,y2 in [(260,190,350,127),(260,190,350,372),(600,127,700,127),(600,372,700,372),(935,127,1025,220),(935,372,1025,260)]:
        parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#444" stroke-width="2.2" marker-end="url(#arrow)"/>')
    parts.extend([
        '<text x="40" y="540" font-family="Arial" font-size="14" fill="#555">RSS includes language runtime and wrapper processes; Java warm-up state is not retained between fresh JVM runs.</text>',
        '<text x="40" y="570" font-family="Arial" font-size="14" fill="#555">APKeep update-only time is not equivalent to DSRVM update-to-verdict time.</text>',
        "</svg>",
    ])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def tex_table(path: Path, caption: str, label: str, headers: list[str], rows: list[list[str]]) -> None:
    def esc(value: str) -> str:
        return value.replace("&", r"\&").replace("%", r"\%").replace("_", r"\_").replace("#", r"\#")
    lines = [
        r"\begin{table*}[t]", r"\centering", r"\small",
        r"\caption{" + esc(caption) + "}", r"\label{" + esc(label) + "}",
        r"\begin{tabular}{" + "l" * len(headers) + "}", r"\hline",
        " & ".join(esc(x) for x in headers) + r" \\",
        r"\hline",
    ]
    lines.extend(" & ".join(esc(x) for x in row) + r" \\" for row in rows)
    lines.extend([r"\hline", r"\end{tabular}", r"\end{table*}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_configuration(path: Path, k: int, seed: int) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    workload = data.get("workload", {})
    if (workload.get("k"), workload.get("seed"), workload.get("batch_size")) != (k, seed, 4):
        raise ValueError(f"{path}: workload metadata mismatch")
    revisions = data.get("baseline_revisions", {})
    if any(revisions.get(name) != pin for name, pin in EXPECTED_REVISIONS.items()):
        raise ValueError(f"{path}: baseline pin mismatch: {revisions}")
    protocol = data.get("protocol", {})
    if (protocol.get("warmups"), protocol.get("repeats")) != (1, 5):
        raise ValueError(f"{path}: expected 1 warm-up and 5 measured repetitions")
    flash = data.get("baselines", {}).get("flash", {})
    if flash.get("status") != "completed":
        raise ValueError(f"{path}: Flash did not complete")
    apkeep = data.get("baselines", {}).get("apkeep", {})
    if apkeep.get("status") != "completed" or apkeep.get("event_count") != 42:
        raise ValueError(f"{path}: APKeep did not complete all 42 primitive events")
    if len(flash.get("raw_repetitions", [])) != 5 or len(apkeep.get("raw_repetitions", [])) != 5:
        raise ValueError(f"{path}: expected five measured repetitions for each external baseline")
    for block_name, block, expected_snapshots in (
        ("atomic-loop", data.get("dsrvm", {}).get("atomic-loop", {}), 7),
        ("apkeep-primitive-loop", data.get("dsrvm", {}).get("apkeep-primitive-loop", {}), 43),
    ):
        for engine in ("incremental-safe-set", "incremental-fec"):
            row = engine_row(block, engine)
            if len(row.get("runs", [])) != 5 or any(len(run) != expected_snapshots for run in row["runs"]):
                raise ValueError(f"{path}: incomplete DSRVM repetitions/snapshots for {block_name}/{engine}")
    if any(len(rep.get("snapshots", [])) != 7 for rep in flash.get("raw_repetitions", [])):
        raise ValueError(f"{path}: Flash must contain seven snapshots in every repetition")
    for rep in apkeep.get("raw_repetitions", []):
        parsed = rep.get("parsed", {})
        if any(len(parsed.get(key, [])) != 43 for key in ("average_update_us", "property_ms", "loop_witness_count")):
            raise ValueError(f"{path}: incomplete APKeep event metrics")
    if data.get("validation", {}).get("apkeep", {}).get("status") != "scope-limited":
        raise ValueError(f"{path}: review changed APKeep validation scope")
    for engine in ("incremental-safe-set", "incremental-fec"):
        status = data.get("validation", {}).get("flash-vs-dsrvm", {}).get(engine, {}).get("status")
        if status != "match":
            raise ValueError(f"{path}: Flash validation failed for {engine}: {status}")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=EXP2_DIR / "output" / "external-baselines")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--k-values", type=int, nargs="+", default=list(DEFAULT_K))
    parser.add_argument("--seeds", type=int, nargs="+", default=list(DEFAULT_SEEDS))
    args = parser.parse_args()
    input_root = args.input_root.resolve()
    out_dir = (args.out_dir or input_root / "report").resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    configs = []
    for k in args.k_values:
        for seed in args.seeds:
            folder = input_root / f"fat-tree-k{k}-b4-s{seed}"
            result_file = folder / "external-baseline-results.json"
            if not result_file.is_file():
                raise FileNotFoundError(f"Missing configuration: {result_file}")
            configs.append((k, seed, folder, load_configuration(result_file, k, seed)))

    by_k: dict[int, dict[str, list[float]]] = {}
    events_by_k: dict[int, dict[str, dict[str, list[float]]]] = {}
    fec_by_k: dict[int, dict[str, list[float]]] = {}
    audit_rows = []
    host_records = set()
    debug_logs = []
    early_mismatches = []

    for k, seed, folder, data in configs:
        values = by_k.setdefault(k, {})
        events = events_by_k.setdefault(k, {})
        workload = data["workload"]
        host_records.add(json.dumps(data.get("host", {}), sort_keys=True))
        safe_a = engine_row(data["dsrvm"]["atomic-loop"], "incremental-safe-set")
        fec_a = engine_row(data["dsrvm"]["atomic-loop"], "incremental-fec")
        safe_p = engine_row(data["dsrvm"]["apkeep-primitive-loop"], "incremental-safe-set")
        fec_p = engine_row(data["dsrvm"]["apkeep-primitive-loop"], "incremental-fec")
        flash = data["baselines"]["flash"]
        apkeep = data["baselines"]["apkeep"]

        for key, row in (("safe_atomic", safe_a), ("fec_atomic", fec_a),
                         ("safe_primitive", safe_p), ("fec_primitive", fec_p),
                         ("safe_primitive_maintenance", safe_p),
                         ("fec_primitive_maintenance", fec_p)):
            metric = "maintenance_ms" if key.endswith("maintenance") else "update_to_verdict_ms"
            values.setdefault(key, []).extend(run_metric(row, metric))

        for rep in flash.get("raw_repetitions", []):
            for snap in rep.get("snapshots", [])[1:]:
                for key, metric in (("flash_native", "update_to_detection_ms"),
                                    ("flash_maintenance", "maintenance_ms"),
                                    ("flash_early", "early_detect_ms"),
                                    ("flash_full_oracle", "full_snapshot_verify_ms")):
                    values.setdefault(key, []).append(float(snap[metric]))
                event = snap.get("event", "unknown")
                events.setdefault(event, {}).setdefault("flash", []).append(float(snap["update_to_detection_ms"]))
        for label, row in (("safe", safe_a), ("fec", fec_a)):
            for run in row.get("runs", []):
                for snap in run[1:]:
                    events.setdefault(snap.get("event", "unknown"), {}).setdefault(label, []).append(float(snap["update_to_verdict_ms"]))

        for rep in apkeep.get("raw_repetitions", []):
            parsed = rep.get("parsed", {})
            for value in parsed.get("average_update_us", [])[1:]:
                values.setdefault("apkeep_update_only_ms", []).append(float(value) / 1000.0)
            for value in parsed.get("property_ms", [])[1:]:
                values.setdefault("apkeep_property_ms", []).append(float(value))

        values.setdefault("safe_rss", []).append(safe_a["peak_process_tree_rss_kib_sampled"] / 1024.0)
        values.setdefault("fec_rss", []).append(fec_a["peak_process_tree_rss_kib_sampled"] / 1024.0)
        for rep in flash.get("raw_repetitions", []):
            values.setdefault("flash_rss", []).append(rep["peak_rss_kib"] / 1024.0)
        for rep in apkeep.get("raw_repetitions", []):
            values.setdefault("apkeep_rss", []).append(rep["peak_rss_kib"] / 1024.0)

        for snap in fec_a.get("fec_statistics_by_snapshot", [])[1:]:
            for metric in ("fec_mask_payload_bytes", "fec_fallback_bytes",
                           "fec_successor_index_bytes", "fec_structure_bytes",
                           "fec_packed_mask_count", "fec_fallback_device_count"):
                fec_by_k.setdefault(k, {}).setdefault(metric, []).append(float(snap[metric]))

        validation = data["validation"]["flash-vs-dsrvm"]
        mismatch_count = sum(len(validation[e].get("mismatches", []))
                             for e in ("incremental-safe-set", "incremental-fec"))
        native_mismatch_count = 0
        log_count = 0
        for rep in flash.get("raw_repetitions", []):
            for snap in rep.get("snapshots", [])[1:]:
                if bool(snap.get("early_loop_detected")) != bool(snap.get("loop")):
                    native_mismatch_count += 1
                    early_mismatches.append(f"k{k}-s{seed}:{snap.get('event')}")
        for log in sorted((folder / "flash").glob("repeat-*.stdout.log")):
            if "DEBUG_CYCLE" in log.read_text(encoding="utf-8", errors="replace"):
                log_count += 1
                debug_logs.append(str(log.relative_to(input_root)))
        audit_rows.append({
            "k": k, "seed": seed, "devices": workload.get("device_count"),
            "edges": workload.get("edge_count"), "atomic_batches": workload.get("atomic_batch_count"),
            "atomic_updates": workload.get("atomic_update_count"), "apkeep_events": apkeep.get("event_count"),
            "flash_safe_validation": validation["incremental-safe-set"]["status"],
            "flash_fec_validation": validation["incremental-fec"]["status"],
            "flash_snapshot_mismatches": mismatch_count,
            "flash_native_early_mismatches": native_mismatch_count,
            "apkeep_validation": data["validation"]["apkeep"]["status"],
            "flash_debug_logs": log_count,
        })

    summary_rows, event_rows = [], []
    for k in args.k_values:
        values = by_k[k]
        def sm(key: str) -> dict[str, Any]:
            return summarize(values.get(key, []))
        representative = next(item[3]["workload"]["device_count"] for item in configs if item[0] == k)
        row = {
            "k": k, "switches": representative,
            "safe_atomic_median_ms": sm("safe_atomic")["median"], "safe_atomic_p95_ms": sm("safe_atomic")["p95"],
            "fec_atomic_median_ms": sm("fec_atomic")["median"], "fec_atomic_p95_ms": sm("fec_atomic")["p95"],
            "flash_atomic_median_ms": sm("flash_native")["median"], "flash_atomic_p95_ms": sm("flash_native")["p95"],
            "safe_primitive_median_ms": sm("safe_primitive")["median"], "safe_primitive_p95_ms": sm("safe_primitive")["p95"],
            "fec_primitive_median_ms": sm("fec_primitive")["median"], "fec_primitive_p95_ms": sm("fec_primitive")["p95"],
            "apkeep_update_only_median_ms": sm("apkeep_update_only_ms")["median"],
            "apkeep_update_only_p95_ms": sm("apkeep_update_only_ms")["p95"],
            "apkeep_property_median_ms": sm("apkeep_property_ms")["median"],
            "safe_rss_mib": sm("safe_rss")["median"], "fec_rss_mib": sm("fec_rss")["median"],
            "flash_rss_mib": sm("flash_rss")["median"], "apkeep_rss_mib": sm("apkeep_rss")["median"],
            "fec_structure_bytes": median(fec_by_k.get(k, {}).get("fec_structure_bytes", [])),
            "fec_mask_bytes": median(fec_by_k.get(k, {}).get("fec_mask_payload_bytes", [])),
            "fec_fallback_bytes": median(fec_by_k.get(k, {}).get("fec_fallback_bytes", [])),
            "fec_successor_index_bytes": median(fec_by_k.get(k, {}).get("fec_successor_index_bytes", [])),
            "fec_packed_mask_groups": median(fec_by_k.get(k, {}).get("fec_packed_mask_count", [])),
            "fec_fallback_devices": median(fec_by_k.get(k, {}).get("fec_fallback_device_count", [])),
        }
        summary_rows.append(row)
        for event, engines in sorted(events_by_k[k].items()):
            for engine, samples in sorted(engines.items()):
                event_rows.append({"k": k, "event": event, "engine": engine,
                                   "median_ms": median(samples), "p95_ms": percentile(samples, 95),
                                   "n": len(samples)})

    write_csv(out_dir / "engine_comparison.csv", summary_rows, list(summary_rows[0]))
    write_csv(out_dir / "event_timing.csv", event_rows, ["k", "event", "engine", "median_ms", "p95_ms", "n"])
    write_csv(out_dir / "matrix_audit.csv", audit_rows, list(audit_rows[0]))
    fec_rows = [{
        "k": r["k"], "mask_payload_bytes": r["fec_mask_bytes"],
        "fallback_bytes": r["fec_fallback_bytes"], "successor_index_bytes": r["fec_successor_index_bytes"],
        "total_structure_bytes": r["fec_structure_bytes"], "packed_mask_groups": r["fec_packed_mask_groups"],
        "fallback_devices": r["fec_fallback_devices"],
    } for r in summary_rows]
    write_csv(out_dir / "fec_representation.csv", fec_rows, list(fec_rows[0]))

    atomic_md, primitive_md, memory_md, fec_md = [], [], [], []
    for r in summary_rows:
        atomic_md.append({"Topology": f"k={r['k']} ({r['switches']} switches)",
                          "Safe-set median / P95": f"{fmt(r['safe_atomic_median_ms'])} / {fmt(r['safe_atomic_p95_ms'])}",
                          "FEC median / P95": f"{fmt(r['fec_atomic_median_ms'])} / {fmt(r['fec_atomic_p95_ms'])}",
                          "Flash median / P95": f"{fmt(r['flash_atomic_median_ms'])} / {fmt(r['flash_atomic_p95_ms'])}"})
        primitive_md.append({"Topology": f"k={r['k']}",
                             "Safe-set update-to-verdict": f"{fmt(r['safe_primitive_median_ms'])} / {fmt(r['safe_primitive_p95_ms'])}",
                             "FEC update-to-verdict": f"{fmt(r['fec_primitive_median_ms'])} / {fmt(r['fec_primitive_p95_ms'])}",
                             "APKeep update-only": f"{fmt(r['apkeep_update_only_median_ms'])} / {fmt(r['apkeep_update_only_p95_ms'])}",
                             "APKeep property median ms": fmt(r["apkeep_property_median_ms"], 0)})
        memory_md.append({"Topology": f"k={r['k']}", "Safe-set MiB": fmt(r["safe_rss_mib"]),
                          "FEC MiB": fmt(r["fec_rss_mib"]), "Flash MiB": fmt(r["flash_rss_mib"]),
                          "APKeep MiB": fmt(r["apkeep_rss_mib"])})
        fec_md.append({"Topology": f"k={r['k']}", "Mask bytes": fmt(r["fec_mask_bytes"], 0),
                       "Fallback bytes": fmt(r["fec_fallback_bytes"], 0),
                       "Successor index bytes": fmt(r["fec_successor_index_bytes"], 0),
                       "Total bytes": fmt(r["fec_structure_bytes"], 0),
                       "Packed groups": fmt(r["fec_packed_mask_groups"], 0),
                       "Fallback devices": fmt(r["fec_fallback_devices"], 0)})

    debug_note = (f"{len(debug_logs)} measured Flash stdout logs contain DEBUG_CYCLE output; "
                  "rerun with flash.debugCycle disabled before accepting Flash timing.") if debug_logs else "No DEBUG_CYCLE diagnostic output was found in measured Flash stdout logs."
    report = [
        "# External-baseline comparison report", "",
        f"Configurations audited: **{len(configs)}** ({len(args.k_values)} topology sizes × {len(args.seeds)} seeds).",
        f"Expected baseline pins: Flash {EXPECTED_REVISIONS['flash']}; APKeep {EXPECTED_REVISIONS['apkeep']}.",
        "",
        "## Atomic update timing", "",
        "Median / P95 in milliseconds. Flash is maintenance plus native EarlyDetector time; DSRVM is update-to-verdict. Flash full-snapshot oracle time is separate.",
        "", md_table(atomic_md, [("Topology","Topology"),("Safe-set median / P95","Safe-set median / P95"),
                                  ("FEC median / P95","FEC median / P95"),("Flash median / P95","Flash median / P95")]),
        "", "## Primitive update timing", "",
        "Median / P95 in milliseconds. APKeep is update-only; its property-check time is separate and reported in whole milliseconds. DSRVM includes update-to-verdict. These values are not a like-for-like end-to-end ranking.",
        "", md_table(primitive_md, [("Topology","Topology"),("Safe-set update-to-verdict","Safe-set median / P95"),
                                    ("FEC update-to-verdict","FEC median / P95"),("APKeep update-only","APKeep median / P95"),
                                    ("APKeep property median ms","APKeep property median ms")]),
        "", "## Peak process-tree RSS", "",
        "Median MiB. RSS includes runtime and wrapper processes. APKeep is launched through script around the JVM; summing parent and child RSS may count shared pages more than once. Validate with PSS before drawing physical-memory conclusions.",
        "", md_table(memory_md, [("Topology","Topology"),("Safe-set MiB","Safe-set MiB"),("FEC MiB","FEC MiB"),
                                  ("Flash MiB","Flash MiB"),("APKeep MiB","APKeep MiB")]),
        "", "## FEC representation", "",
        "Median post-update structural estimates in bytes; these are not total process RSS.",
        "", md_table(fec_md, [("Topology","Topology"),("Mask bytes","Mask bytes"),("Fallback bytes","Fallback bytes"),
                              ("Successor index bytes","Successor index bytes"),("Total bytes","Total bytes"),
                              ("Packed groups","Packed groups"),("Fallback devices","Fallback devices")]),
        "", "## Experimental fairness and interpretation", "",
        "- DSRVM is Python; Flash and APKeep are Java. Results characterize these implementations and runtimes, not language-independent algorithm complexity.",
        "- DSRVM warm-up and measured repetitions share a Python process. The external runner launches a fresh JVM for warm-up and each measured repetition, so Java JIT state is not retained from warm-up into measurement.",
        "- RSS includes interpreter/JVM and wrapper overhead; it is not algorithm-only memory.",
        "- APKeep average update time excludes its property-check time. Integer-millisecond property timing has insufficient resolution for many short events. APKeep exposes affected-update witnesses, not a complete current-state loop snapshot API.",
        "- Flash full-snapshot boolean is the correctness oracle. EarlyDetector latency is separate; do not add full-snapshot time to Flash native latency.",
        "- Flash diagnostics: " + debug_note,
        "- Flash early-detector/full-snapshot disagreements detected: " + str(len(early_mismatches)) + ".",
        "- Five seeds and five measured repetitions are reported using medians and tail percentiles; medians alone do not establish statistical significance.",
        "", "## Generated files", "",
        "- engine_comparison.csv, event_timing.csv, matrix_audit.csv, fec_representation.csv",
        "- engine_comparison.tex, primitive_timing.tex, memory_comparison.tex",
        "- atomic_latency.svg, primitive_timing.svg, memory_rss_all.svg, memory_rss_without_apkeep.svg",
        "- fec_representation.svg, event_latency.svg, measurement_methodology.svg, summary.json",
        "", "The current matrix is preliminary performance evidence until the Java warm-up process model is made symmetric and Flash diagnostic output is disabled."
    ]
    (out_dir / "report.md").write_text("\n".join(report) + "\n", encoding="utf-8")

    tex_table(out_dir / "engine_comparison.tex", "Atomic update-to-verdict latency (median / P95, ms).",
              "tab:external-atomic-latency", ["Topology","DSRVM Safe-set","DSRVM FEC","Flash"],
              [[f"k={r['k']}",f"{fmt(r['safe_atomic_median_ms'])} / {fmt(r['safe_atomic_p95_ms'])}",
                f"{fmt(r['fec_atomic_median_ms'])} / {fmt(r['fec_atomic_p95_ms'])}",
                f"{fmt(r['flash_atomic_median_ms'])} / {fmt(r['flash_atomic_p95_ms'])}"] for r in summary_rows])
    tex_table(out_dir / "primitive_timing.tex", "Primitive timing (median / P95, ms). APKeep is update-only; DSRVM is update-to-verdict.",
              "tab:external-primitive-latency", ["Topology","DSRVM Safe-set","DSRVM FEC","APKeep update-only"],
              [[f"k={r['k']}",f"{fmt(r['safe_primitive_median_ms'])} / {fmt(r['safe_primitive_p95_ms'])}",
                f"{fmt(r['fec_primitive_median_ms'])} / {fmt(r['fec_primitive_p95_ms'])}",
                f"{fmt(r['apkeep_update_only_median_ms'])} / {fmt(r['apkeep_update_only_p95_ms'])}"] for r in summary_rows])
    tex_table(out_dir / "memory_comparison.tex", "Peak sampled process-tree RSS (median MiB); includes runtime and wrapper overhead.",
              "tab:external-memory", ["Topology","DSRVM Safe-set","DSRVM FEC","Flash","APKeep"],
              [[f"k={r['k']}",fmt(r["safe_rss_mib"]),fmt(r["fec_rss_mib"]),fmt(r["flash_rss_mib"]),fmt(r["apkeep_rss_mib"])] for r in summary_rows])

    categories = [f"k={r['k']}" for r in summary_rows]
    grouped_bar_svg(out_dir / "atomic_latency.svg", "Atomic update-to-verdict latency",
                    "DSRVM Safe-set / FEC and Flash native detector; median across seeds and repeats.",
                    categories, [("DSRVM Safe-set",[r["safe_atomic_median_ms"] for r in summary_rows]),
                                 ("DSRVM FEC",[r["fec_atomic_median_ms"] for r in summary_rows]),
                                 ("Flash native",[r["flash_atomic_median_ms"] for r in summary_rows])],
                    "Median milliseconds")
    grouped_bar_svg(out_dir / "primitive_timing.svg", "Primitive update timing",
                    "APKeep is update-only; DSRVM includes update-to-verdict. Timing boundaries differ.",
                    categories, [("DSRVM Safe-set verdict",[r["safe_primitive_median_ms"] for r in summary_rows]),
                                 ("DSRVM FEC verdict",[r["fec_primitive_median_ms"] for r in summary_rows]),
                                 ("APKeep update-only",[r["apkeep_update_only_median_ms"] for r in summary_rows])],
                    "Median milliseconds")
    grouped_bar_svg(out_dir / "memory_rss_all.svg", "Peak process-tree RSS: all implementations",
                    "Log scale; includes runtime and wrapper overhead. APKeep RSS requires PSS validation.",
                    categories, [("DSRVM Safe-set",[r["safe_rss_mib"] for r in summary_rows]),
                                 ("DSRVM FEC",[r["fec_rss_mib"] for r in summary_rows]),
                                 ("Flash",[r["flash_rss_mib"] for r in summary_rows]),
                                 ("APKeep",[r["apkeep_rss_mib"] for r in summary_rows])],
                    "MiB (log scale)", log10=True)
    grouped_bar_svg(out_dir / "memory_rss_without_apkeep.svg", "Peak process-tree RSS: DSRVM and Flash",
                    "Linear scale, excluding APKeep to make smaller differences legible.",
                    categories, [("DSRVM Safe-set",[r["safe_rss_mib"] for r in summary_rows]),
                                 ("DSRVM FEC",[r["fec_rss_mib"] for r in summary_rows]),
                                 ("Flash",[r["flash_rss_mib"] for r in summary_rows])],
                    "MiB")
    grouped_bar_svg(out_dir / "fec_representation.svg", "FEC representation components",
                    "Median post-update structural estimates; not process RSS.",
                    categories, [("Mask payload",[r["fec_mask_bytes"] for r in summary_rows]),
                                 ("Fallback",[r["fec_fallback_bytes"] for r in summary_rows]),
                                 ("Successor index",[r["fec_successor_index_bytes"] for r in summary_rows])],
                    "Bytes")
    event_keys = sorted({(row["k"], row["event"]) for row in event_rows})
    event_categories = [f"k{k}: {event}" for k, event in event_keys]
    event_lookup = {(row["k"], row["event"], row["engine"]): row["median_ms"] for row in event_rows}
    grouped_bar_svg(out_dir / "event_latency.svg", "Per-event atomic latency",
                    "Event medians by topology; event types are not collapsed into one mean.",
                    event_categories,
                    [("DSRVM Safe-set",[event_lookup.get((k,event,"safe")) for k,event in event_keys]),
                     ("DSRVM FEC",[event_lookup.get((k,event,"fec")) for k,event in event_keys]),
                     ("Flash native",[event_lookup.get((k,event,"flash")) for k,event in event_keys])],
                    "Median milliseconds", width=1800, height=820)
    methodology_svg(out_dir / "measurement_methodology.svg")

    summary = {
        "input_root": str(input_root),
        "configurations": [{"k":k,"seed":seed,"path":str(path)} for k,seed,path,_ in configs],
        "expected_revisions": EXPECTED_REVISIONS,
        "host_records": sorted(host_records),
        "matrix_audit": audit_rows,
        "engine_comparison": summary_rows,
        "event_timing": event_rows,
        "flash_debug_logs": debug_logs,
        "flash_native_early_mismatches": early_mismatches,
        "fairness_flags": {"python_java_runtime_difference": True,
                           "java_warmup_not_retained_between_processes": True,
                           "flash_debug_instrumentation_detected": bool(debug_logs),
                           "apkeep_scope_limited": True,
                           "rss_includes_runtime_and_wrapper_processes": True}
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Audited {len(configs)} configurations. Report: {out_dir}")
    print("Generated CSV, Markdown, LaTeX, SVG plots, methodology diagram, and summary.json.")
    if debug_logs:
        print(f"WARNING: DEBUG_CYCLE found in {len(debug_logs)} measured Flash logs.")
    print("WARNING: Java warm-up and measured repetitions use separate JVM processes.")
    print("WARNING: APKeep timing and validation have narrower scope than DSRVM full update-to-verdict.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
