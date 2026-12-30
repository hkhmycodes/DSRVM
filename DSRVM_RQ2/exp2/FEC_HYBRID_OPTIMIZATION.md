# Hybrid packed-FEC optimization

This branch is based on `perf/rq2-fec-compact-memory`. It is intentionally separate from PR #5 and keeps the packed-memory design.

## Implemented changes

1. **Speed-aware FEC selection.** Each device uses a packed FEC only when its estimated storage is smaller than the compact action-ID fallback by at least `fec_min_saving`. The default is 0.20 (20%). The policy is configurable at model construction and through the benchmark CLI.
2. **Merge-based successor traversal.** `PackedSuccessorIndex.iter_merged()` merges sorted old/new target arrays and decodes each mask once. Changed-mask detection visits only modified devices.
3. **Class-local device updates.** Ordinary rule updates no longer expand a device's entire action vector, rebuild its FEC/fallback representation, or reconstruct its successor index. Packed FEC updates clear and reassign only affected membership bits. Fallback updates edit only affected action codes and append an action-table entry only when a new action is introduced. The representation type is retained during ordinary updates; the policy threshold selects the initial representation.
4. **Incremental successor projection.** `replace_class_targets()` moves only changed class bits between successor rows. Port-only changes leave the successor index object untouched because reachability and loop verification depend on next hops, not output-port labels.
5. **Targeted boundary collapse.** Boundary retirement checks only the class groups actually being merged. Fallback vectors are collapsed using native array slices, while FEC/successor/cache masks are remapped by visiting set memberships through one old-to-new class map.
6. **Direct class-successor index.** Added after profiling showed that loop recomputation repeatedly decoded target-labelled masks to find one successor for a class. The rewrite-free RQ2 fragment stores one compact 16-bit next-device ID per device/class pair when possible (32-bit otherwise), in one contiguous typed array indexed by `device * K + class`. Loop-cache construction, affected-class recomputation, change detection, and old/new reverse-closure construction use direct lookups. The index is updated on next-hop changes and remapped on boundary splits/collapses. It stores only the next device because the current reachability/loop workloads use identity header rewrites; a rewrite-enabled extension must also store the successor-class ID. Its bytes are included in `fec_successor_index_bytes` and `fec_structure_bytes`; it is therefore charged against the memory-saving target. The original target-labelled index remains for grouped reachability traversal.

## Same-workload baseline

`fec_cached_successors.py` is a frozen copy of `DSRVM_RQ2/exp2/fec.py` from `perf/rq2-fec-cached-successors` at the start of this branch. It is exposed as the `incremental-fec-cached` engine. The optimized implementation is `incremental-fec`.

The orchestrator runs the cached baseline and each selected FEC threshold against the same generated workload, checks every measured snapshot against the independent graph-walk oracle, and records median/P95/P99 update-to-verdict latency, process-tree RSS, and FEC structure bytes.

## Run the recommended matrix

From this directory on the Ubuntu VM:

```bash
bash run_fec_matrix.sh
```

Defaults: k = 4, 8, 16; seeds = 1, 2, 3, 4, 5; thresholds = 0.0, 0.1, 0.2, 0.3, 0.4, 0.5; one warmup; five measured repetitions. The script runs both loop and reachability tracks and compares the new policies with the frozen cached-successor implementation.

The matrix can be narrowed or extended using environment variables, for example:

```bash
K_VALUES="4 8" SEEDS="11 12 13" REPEATS=7 bash run_fec_matrix.sh
```

Results are written to `output/fec-hybrid-sweep/` as workload JSON, result JSON, and Markdown summaries. Keep the raw JSON files: they contain per-snapshot timings and memory values.

## Fresh-process benchmark

The original `run_fec_matrix.sh` sweeps multiple thresholds and tracks in one Python process. Python's allocator can retain memory from an earlier configuration, so its sampled process RSS is not an independent per-configuration measurement.

Use the isolated runner for the next memory/runtime evaluation:

```bash
bash run_fec_matrix_isolated.sh
python summarize_fec_isolated.py
```

The isolated runner launches one Python process per topology, seed, track, engine, and threshold. It stores each result separately below `output/fec-hybrid-isolated/`, keeps one workload file per topology/seed, and provides `COMPARISON.md` with seed-matched latency, RSS, and FEC-structure comparisons. The isolated run is more process-intensive than the original sweep, but its RSS measurements are not contaminated by preceding thresholds or tracks.

## Evaluation rules

- Compare each optimized threshold with `incremental-fec-cached` for the same k, seed, batch size, and track.
- Report median and P95 update-to-verdict latency, plus process-tree RSS and `fec_structure_bytes`.
- Verify all verdicts and snapshot counts; the runner aborts if the independent oracle or repeat determinism check fails.
- Assess the k=16 structure-memory target separately from full process RSS. The structure metric excludes interpreter/runtime and verification-cache overhead.
- Do not select a threshold solely because it meets the memory target. Choose the lowest threshold that achieves the agreed memory reduction while keeping median and P95 update latency within the target.
- Do not claim the acceptance targets are met until the matrix has actually been run on the same host/software environment for both engines.

## Current acceptance targets

| Metric | Target |
|---|---:|
| k=16 FEC structure memory | below 400 KB |
| Memory reduction vs cached-successor baseline | at least 40% |
| Median update latency | within 15% of cached-successor |
| Verdict correctness | all snapshots match the independent oracle |
| P95 latency | no major regression |
