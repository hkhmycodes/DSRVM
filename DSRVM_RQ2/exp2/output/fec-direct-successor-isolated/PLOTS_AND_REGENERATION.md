# FEC plots and architecture diagram

The plotting script is at DSRVM_RQ2/exp2/plot_fec_results.py. It reads the raw
JSON results in this directory, not copied values from COMPARISON.md.

Before plotting, it validates the complete k=4, 8, 16 matrix; seeds 1–5;
both loop and reach tracks; both cached and threshold-0.20 configurations;
one warmup, five measured repetitions, and 30 update observations per file.
It also checks matched workload SHA-256 hashes and equal cached/hybrid
forwarding verdicts for all 30 seed/track/topology pairs.

## Regenerate

From the repository root:

    cd DSRVM_RQ2/exp2
    python3 -m pip install -r requirements-plot.txt
    python3 plot_fec_results.py

By default, outputs are written to:

    output/fec-direct-successor-isolated/figures/

The script produces PNG (300 dpi), PDF, and SVG versions. It also writes
fec_aggregate_metrics.csv and fec_seed_metrics.csv. The CSV files preserve the
numerical values used in the plots. If the previous hybrid matrix is present
and has matching workload hashes, an additional before/after plot is created.

Useful options:

    python3 plot_fec_results.py --formats png,pdf
    python3 plot_fec_results.py --dpi 450
    python3 plot_fec_results.py --out-dir output/fec-direct-successor-isolated/paper-figures

## Generated figures

| Figure | Purpose |
|---|---|
| fec_update_latency_median | Cached vs hybrid median update-to-verdict latency |
| fec_latency_change_percent | Median, P95, and P99 changes relative to cached |
| fec_memory_structure_and_rss | FEC structure size and process-tree RSS, shown separately |
| fec_update_phase_breakdown | Update maintenance and verification phase medians |
| fec_per_seed_latency | Five seed-level latency medians |
| fec_direct_successor_vs_previous_hybrid | New vs previous hybrid, when workload hashes match |
| fec_aggregation_coverage | Average grouped FEC count and fallback-device count |
| fec_hybrid_direct_successor_architecture | Conceptual diagram of the representation and update paths |

## Interpretation cautions

1. Negative latency change means the hybrid is faster; positive means slower.
2. fec_structure_bytes measures the reported FEC representation, not total
   process memory. Peak RSS includes the interpreter/runtime and other data
   structures, so the script plots it separately.
3. The architecture diagram is conceptual and describes the tested
   single-next-hop, destination-prefix, unchanged-header forwarding fragment.
4. The previous-hybrid comparison is only produced when old and new files have
   matching workload SHA-256 hashes.
