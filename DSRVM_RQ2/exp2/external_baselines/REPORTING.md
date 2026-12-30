# External-baseline reporting

This folder contains the reproducible data-to-artifact reporting pipeline for the APKeep / Flash matrix.

## Run

From the DSRVM_RQ2/exp2 directory:

    python external_baselines/generate_external_baseline_report.py

The default input is output/external-baselines/. The default output is output/external-baselines/report/.

The generator expects all 15 configurations: fat-tree k=4, 8, and 16; seeds 1 through 5; batch size 4; one warm-up and five measured repetitions; and the pinned Flash and APKeep revisions in each JSON.

Override paths or matrix dimensions:

    python external_baselines/generate_external_baseline_report.py \
      --input-root output/external-baselines \
      --out-dir output/external-baselines/report \
      --k-values 4 8 16 --seeds 1 2 3 4 5

Run helper tests from DSRVM_RQ2/exp2:

    python -m unittest external_baselines.test_external_baseline_reporting

## Generated files

- engine_comparison.csv and report.md: atomic timing, primitive timing, memory summaries.
- event_timing.csv: per-event timing by topology and engine.
- matrix_audit.csv: configuration, revision, correctness, APKeep scope, and debug-log audit.
- fec_representation.csv: FEC mask, fallback, successor-index, and total structure estimates.
- engine_comparison.tex, primitive_timing.tex, memory_comparison.tex: standalone LaTeX tables.
- atomic_latency.svg: Safe-set / FEC / Flash atomic update-to-verdict comparison.
- primitive_timing.svg: APKeep update-only beside DSRVM update-to-verdict; the different boundaries are stated in the figure.
- memory_rss_all.svg: all four engines on a logarithmic axis.
- memory_rss_without_apkeep.svg: DSRVM and Flash memory on a linear axis.
- fec_representation.svg: FEC representation components, not total process RSS.
- event_latency.svg: atomic event-level timing.
- measurement_methodology.svg: workflow and validation-scope diagram.
- summary.json: machine-readable aggregate results and detected fairness flags.

SVG is vector artwork and does not require Matplotlib, Pandas, or another plotting package.

## Interpretation rules

1. Atomic timing: Flash native maintenance plus EarlyDetector is compared with DSRVM update-to-verdict. Flash full-snapshot oracle time remains separate.
2. Primitive timing: APKeep native average update time excludes property-check time and is not equivalent to DSRVM update-to-verdict. The report labels this boundary difference.
3. Memory: RSS includes the interpreter/JVM and wrapper processes. Because APKeep is run through script, summing parent and child RSS may double-count shared pages. Validate with PSS before claiming physical-memory ratios.
4. Runtime: DSRVM warm-up and measured repetitions share one Python process. Java warm-up and each measured repetition use fresh JVM processes, so JIT state is not retained. The report states this explicitly.
5. Flash diagnostics: the generator scans measured Flash stdout logs for DEBUG_CYCLE and flags the timing matrix if found.
6. Correctness: generation stops if any Flash full-snapshot validation is not match, if a configuration or pinned revision is missing, or if APKeep's validation scope differs from scope-limited.

The generated report does not declare the current timing protocol fully symmetric. It preserves known limitations so downstream tables and figures cannot silently omit them.
