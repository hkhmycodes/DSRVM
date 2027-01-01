# Post-processing the full generalized RQ1 experiment

This package processes the completed full-generalized-v1 experiment. It does not rerun Part A, Part B, DSRVM, or the auxiliary tests.

## Input files

Run from DSRVM_RQ2/exp1. The default input directory is:

    results/full-generalized-v1/

It must contain:
- partA_seed1.json through partA_seed5.json
- partB_seed1.json through partB_seed5.json
- tablemiss.json
- selftest.json
- generalized_selftest.json

The processor is intentionally specific to the uploaded full-generalized-v1 profile:
- Seeds 1–5.
- Part A: 25 accepted scenarios per fault class per seed, eight classes.
- Part B: 50 scenarios per seed, 20 effective events per scenario.
- DNF probability 0.25.
- Legacy non-identity rewrite probability 0.25.
- General Boolean match probability 0.4.
- General rewrite probability 0.4.

It refuses missing or extra seed files, profile/quota mismatches, failed auxiliary checks, non-zero semantic/invariant/witness/locality/decomposition/incremental failures, and inconsistent dynamic-coverage counters. Do not use this script for the earlier legacy-profile RQ1 run.

## Run locally

From the exp1 directory:

    python3 process_full_generalized.py
    python3 plot_full_generalized.py

Or run both steps:

    bash postprocess_full_generalized.sh

To specify another input folder:

    bash postprocess_full_generalized.sh results/full-generalized-v1

## Generated outputs

The following are written into results/full-generalized-v1:

- report.md — detailed report from the existing exp1 report generator, with provenance and profile notes appended.
- table_partA.tex — Part A per-fault-class LaTeX table.
- table_partB_events.tex — Part B event histogram table.
- table_dynamic_coverage.tex — added/modified/removed rule-version coverage.
- per_seed_summary.csv — compact per-seed data for audit and variability analysis.
- aggregate_results.json — machine-readable totals, per-class/event summaries, per-seed summaries, provenance and input hashes.
- SHA256SUMS.txt — SHA-256 checksums of the 13 input JSON files consumed by the processor.
- diagrams/ — six publication-ready SVG vector figures.

The SVG files can be converted to PDF with Inkscape when required:

    for f in results/full-generalized-v1/diagrams/*.svg; do
        inkscape "$f" --export-type=pdf
    done

## Interpretation and scope

- INVALID in Part B means that the current forwarding state violates the sampled intent. It is not itself a DSRVM/oracle disagreement or an experiment failure.
- Rule-of-three bounds use 1,000 and 250 independent scenarios for Part A and Part B. Do not use the 5,250 correlated Part B states as the independent denominator.
- Device-wise decomposition is an in-process software decomposition, not a distributed or multi-process control plane.
- The randomized generalized AST generator is bounded-depth. Do not describe this randomized experiment as exhaustive over all Boolean expressions.
- The full-generalized-v1 folder does not include the supplementary OVS cross-check. Do not import OVS results from the earlier legacy-profile run into this report.

The experiment/results are tied to source commit:

    476493da75f5867564ef789cbc957eb52be64298

The processor records this commit, the exact command/profile and SHA-256 hashes of all raw input JSON files in aggregate_results.json.
