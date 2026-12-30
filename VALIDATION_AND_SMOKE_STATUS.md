# Validation performed on the delivered RQ2 package

## Automated tests

Command:

```bash
python3 -m unittest discover -s exp2 -p 'test*.py' -v
```

Result: **11 tests passed**. Coverage includes the existing incremental regression suite, standard fat-tree node/link counts, pointwise transition comparison against the original symbolic DSRVM builder on k=4 across every update batch, independent graph-walk verdict checks, loop creation/persistence/removal, Safe-Set metrics, and serial/parallel equivalence.

## Exp1 compatibility smoke test

Command:

```bash
bash exp1/run_exp1.sh --quick --out results/rq2-compat-quick
```

Result: **PASS**. The quick profile exercised 16 fault-directed instances (two per class), three runtime scenarios with 15 effective events, the direct table-miss test, and all configured invariants/witness checks. It found zero forwarding mismatches, verdict disagreements, witness failures, locality failures, or invariant failures. This is a quick compatibility check, not the full five-seed Exp1 run.

## Fat-tree RQ2 smoke workloads

See `exp2/output/rq2-final-smoke/SMOKE_RUNS.md`, the exact workload JSON, raw result JSON, and per-run Markdown summaries.

- k=4: 20 switches; reachability and loop tracks; serial and 2-worker configurations.
- k=8: 80 switches; loop track; serial and 4-worker configurations.
- k=16: 320 switches; loop track; serial and 4-worker configurations.

All measured snapshots matched the independent graph walk. The process-pool path was slower than the serial path in these preliminary runs; no parallel speedup is claimed.

## Scope still outstanding

1. Run the full multi-seed / multi-size / multi-batch / worker-count matrix in `run_rq2_matrix.sh` on a stable benchmark host.
2. Optimize parallel task granularity and serialization only as separately versioned implementations, retaining the same correctness gate.
3. Integrate pinned Flash, APKeep, and Tulkun adapters for identical fat-tree workloads before claiming the external-tool portion of RQ2.
4. Conduct the later Mininet/OVS validation separately. The current emulator-independent workload assumes fixed links and does not model ECMP or header rewrites.
