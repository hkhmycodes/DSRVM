# Matched implementation baselines and FEC opportunity workloads

## Purpose

Compare the FEC contribution first against algorithms consuming exactly the same fat-tree forwarding state, prefix classes, atomic update batches, and reachability/loop queries. The primary non-FEC comparator is **incremental-safe-set**, the strongest existing in-repository mode without adaptive FEC grouping and the direct successor representation.

## Baseline set

| Engine | Role | What it isolates |
|---|---|---|
| rebuild | Full-reconstruction reference | Rebuilds the interval relation and recomputes verdicts after each batch. |
| incremental-interval | Incremental relation baseline | Updates changed device/prefix ranges but re-verifies all sources in affected classes. |
| incremental-safe-set | **Primary non-FEC baseline** | Uses the old/new reverse-reachable Safe Set to limit source re-verification, without the proposed FEC representation. |
| incremental-fec-cached | FEC ablation | Frozen cached-successor FEC implementation; isolates the newer representation/index work. |
| incremental-fec | Proposed method | Adaptive per-device FEC/fallback storage, direct class-successor index, and incremental old/new Safe-Set maintenance. |

The primary comparison is incremental-fec versus incremental-safe-set: same model and property scope, but the latter omits the proposed FEC representation. Comparison with incremental-fec-cached isolates the additional direct-successor/representation optimizations. Rebuild and incremental-interval are useful context, but are not the strongest baseline.

## Matched protocol

The new run script executes one engine per fresh process. For each topology/seed it generates one workload file and passes that exact file to every engine and both tracks. All engines run serially with one worker, the same warm-up/repetition count, the same atomic batches and snapshot boundaries. The script checks byte-identical workload files. It uses `--no-audit-metrics`: diagnostic full-state copies and FEC Safe-Set audit counters are not part of the timed update path or retained for the RSS measurement. The correctness oracle still runs after the timer for every snapshot. The independent graph-walk oracle and summary tool reject any workload-hash or snapshot-verdict mismatch.

Report update-to-verdict median, P95 and P99, initial construction and verification, process-tree RSS, and (for FEC engines) internal FEC structure bytes. FEC structure bytes are not total memory. Keep each external process within the same CPU quota and host conditions.

## Where a win is plausible

FEC grouping is most promising when packet-class count K is large relative to the number of distinct local actions at each device. Many classes then share one local action mask or successor-labelled mask. The direct successor array is most likely to help repeated (device, class) next-hop lookup, especially during loop checking and old/new dependency-closure construction.

The other favorable condition is update locality: when the changed-source Safe Set is small relative to the full graph, the cost of maintaining and refreshing only that region can be amortized. Broad update batches or high local-action diversity reduce this opportunity.

To test this rather than assume it, the workload generator subdivides each destination /24 into 1, 2, 4, or 8 disjoint equal-length prefixes while retaining the same topology and next-hop choices. It creates more semantic packet classes/rules with repeated local actions. Separately vary batch size (for example 1, 4, 8) to change update locality. This is a controlled stress test, not a claim that every deployed network has this distribution.

A credible win requires improvements against incremental-safe-set on matched runs. A smaller FEC data structure alone is not enough: measure process-tree RSS separately. Expect the benefit to weaken for high-action-entropy tables, small K, large updates, or reachability cases dominated by broad graph traversal.

## Run

From DSRVM_RQ2/exp2:

    # Original class multiplicity
    bash run_fec_baseline_matrix.sh
    python3 summarize_fec_baseline_matrix.py --input-dir output/fec-baseline-matrix/classes-1-batch-4

    # Increase class multiplicity; run each value separately
    for m in 2 4 8; do
      PREFIXES_PER_EDGE="$m" K_VALUES="4 8 16" bash run_fec_baseline_matrix.sh
      python3 summarize_fec_baseline_matrix.py --input-dir "output/fec-baseline-matrix/classes-$m-batch-4"
    done

    # Hold class multiplicity fixed and vary update batch size
    for b in 1 8; do
      BATCH_SIZE="$b" PREFIXES_PER_EDGE=4 bash run_fec_baseline_matrix.sh
      python3 summarize_fec_baseline_matrix.py --input-dir "output/fec-baseline-matrix/classes-4-batch-$b"
    done

For a reduced smoke run, override K_VALUES, SEEDS, TRACKS, ENGINES, WARMUPS, and REPEATS. Defaults are k=4,8,16, seeds 1–5, both tracks, five engines, one warm-up, five repetitions, six atomic batches, and batch size four.

## External tools

APKeep and Flash are the active external artifact comparisons and must be invoked through pinned public artifacts and adapters. Their native models, query scopes, and update semantics differ. Conversion overhead, unsupported constructs, topology scope and any restricted verdict interface must be stated. Do not substitute a local reimplementation or merge incompatible metrics into a single ranking. Tulkun was evaluated as a diagnostic but is excluded from the active baseline set: its v4 live incremental results disagreed with DSRVM on 14/56 endpoint pairs across three repeats, while its independent clean final-FIB check matched 56/56. Do not use its timing or correctness data as a baseline result. The matched in-repository matrix remains the controlled algorithmic comparison; active external artifact comparisons are a separate layer.
