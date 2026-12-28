# DSRVM experiment package

This bundle preserves the original `exp1/` semantic-consistency experiment and `exp2/` reachability/loop-verification work. It adds an updated fat-tree RQ2 benchmark with device decomposition, process-worker parallelism, incremental interval maintenance, Safe-Set selective verification, transaction-level orchestration, and adaptive bit-sliced FEC aggregation.

## Quick start

Requirements: Python 3.10+ (Linux recommended; sampled process-tree RSS uses `/proc`). The experiment code uses the Python standard library only.

```bash
# Run the previous incremental regression tests and the new orchestration tests.
python3 -m unittest discover -s exp2 -p 'test*.py' -v

# Generate a k=4 fat-tree and run all DSRVM execution modes.
python3 exp2/run_rq2.py --k 4 --batch-size 4 --seed 1 \
  --workers 1 2 4 --engines rebuild incremental-interval incremental-safe-set incremental-fec \
  --warmups 2 --repeats 10
# The FEC engine is currently serial; worker-count ablations apply to the other modes.

# A larger k=8 example.
python3 exp2/run_rq2.py --k 8 --batch-size 8 --seed 1 \
  --workers 1 2 4 8 --warmups 2 --repeats 10
```

The runner writes the exact workload JSON, raw result JSON, and a Markdown summary under `exp2/output/rq2/` by default. Every initial and post-batch verdict is checked against an independent graph walk outside the timing interval. The workload SHA-256 is stored in the result.

## New RQ2 material

- `exp2/fat_tree.py` - deterministic standard k-ary fat-tree generator and update streams.
- `exp2/incremental.py` - online interval partition, local rule tables, batched updates, Safe-Set caches, optional process-worker orchestration.
- `exp2/fec.py` - device-local action FEC masks, bit-sliced loop/reachability propagation, and old/new bit-sliced Safe-Set maintenance.
- `exp2/fec.py` - device-local action FEC masks, bit-sliced loop/reachability propagation, and old/new bit-sliced Safe-Set maintenance.
- `exp2/rq2_orchestrator.py` - benchmark driver, coordinator, memory sampling, independent graph-walk checker, and timing boundaries.
- `exp2/run_rq2.py` - CLI that generates and executes a workload.
- `exp2/test_rq2_orchestrator.py` - topology, correctness, loop lifecycle, Safe-Set, and serial/parallel equivalence tests.
- `exp2/RQ2_DESIGN_AND_PROTOCOL.md` - revised RQ2, experiment matrix, claims/limitations, baseline protocol, and follow-on Mininet design.
- `run_rq2_matrix.sh` - example multi-size / multi-seed driver (edit the matrix to match available resources).

## Important interpretation note

The process-worker implementation is a correct experimental parallelization path, but its early smoke runs were slower than serial execution at the tested sizes. Therefore this package does **not** claim parallel speedup. The experiment is designed to measure coordination overhead and the break-even point. Any subsequent compiled/native acceleration must be a separately versioned implementation and pass the same correctness tests.

The Exp2 import path supports both the standalone `exp1/` folder in this bundle and the existing repository layout `Exp1/exp1_bundle/exp1/`. If adding this to the current GitHub repository, upload the new `exp2/` folder at the repository root; the existing Exp1 copy can remain where it is.

The new RQ2 code implements the DSRVM-side factorial comparison. It does not yet provide validated fat-tree input adapters for Flash, APKeep, and Tulkun. The design document specifies how to complete those external comparisons; do not describe RQ2b as complete until the same workload digest and verdict scope have been run through the public artifacts.

## Scope of the current fat-tree fragment

The current workload represents each edge switch as an attached host subnet and models the switches only. It uses destination-prefix matching, one next hop per rule, unchanged headers, and fixed links. It does not yet model ECMP, header rewriting, ACLs, or dynamic link-state changes. The later Mininet stage should instantiate real hosts behind edge switches and validate state extraction and packet-level behavior. Link-failure experiments require incremental link-state support before they are added to the claim set.

## Previous Experiment 2 files

The earlier `benchmark.py`, `track_a/` and `track_b/` implementations, result notes, and `incremental_algorithm.md` are retained for traceability. Their earlier small-topology / Internet2 projection numbers are not silently replaced by the new fat-tree smoke runs.
