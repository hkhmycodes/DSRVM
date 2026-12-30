# External-baseline comparison protocol

This folder contains the active workload adapters for APKeep and Flash. The Tulkun source patch, parser, and smoke outputs are retained as an archived diagnostic investigation, not as an active baseline. This protocol is separate from the original DSRVM RQ2 benchmark and does not combine incompatible interfaces into a single performance ranking.

The full chronological record of the Tulkun investigation—including the initial live-update failure, null-CIB and trie repairs, DROP/modify adapter changes, v3/v4 reporting attempts, final mismatch evidence, and retirement rationale—is documented in [TULKUN_BASELINE_RETIREMENT.md](TULKUN_BASELINE_RETIREMENT.md). Tulkun is retained for auditability only; it is not an active baseline.

## 1. Environment

Build the upstream sources first, following ../external_baselines/README.md
and the setup/build scripts in exp2:

    bash setup_external_baselines.sh
    bash build_external_baselines.sh

The comparison runner expects:

- DSRVM's Python environment with the packages used by exp2.
- Vendor checkouts at the exact pinned revisions in external_baselines/README.md.
  The runner checks each selected checkout's HEAD before starting and refuses
  to benchmark a different upstream revision.
- APKeep built at vendor/apkeep/target/apkeep-1.0.0.jar (JDK 11).
- Flash built at vendor/flash/flash.jar (JDK 17).
- util-linux script for APKeep's JLine command interface.

Activate the Python environment used for DSRVM before running. The runner uses
that interpreter by default for DSRVM subprocesses; set PYTHON_DSRVM explicitly
when the orchestration interpreter and DSRVM interpreter differ. Point the active baseline runtimes at the installed JDKs if they are not already selected:

    export JAVA_HOME_APKEEP=/usr/lib/jvm/java-11-openjdk-amd64
    export JAVA_HOME_FLASH=/usr/lib/jvm/java-17-openjdk-amd64
    export PYTHON_DSRVM="$HOME/venvs/dsrvm-rq2/bin/python"

For active comparisons, activate the DSRVM environment and set PYTHON_DSRVM when the orchestration and DSRVM interpreters differ. Tulkun's archived planner environment is not required.

Use a different --out-dir for each single-tool debugging run; otherwise a later
single-tool run with the same k/seed replaces the combined summary JSON from the
previous run. The full matrix driver keeps each k/seed tuple isolated.

Java heap size defaults to 4 GiB and can be changed with --java-heap or the tool-specific *_JAVA_OPTS environment variables.

## 2. Smoke run

From DSRVM_RQ2/exp2:

    python3 external_baselines/run_external_baselines.py \
      --k 4 --seed 1 --batch-size 4 \
      --warmups 1 --repeats 3 \
      --tools flash apkeep

The runner derives a unique output directory for this k/seed/batch tuple:

    output/external-baselines/fat-tree-k4-b4-s1/

It stores:
- the canonical atomic workload and derived tool-specific workload files;
- the exact Flash text input;
- per-repeat stdout/stderr logs;
- DSRVM reference result JSON for each matching update protocol;
- external-baseline result JSON and a Markdown summary.

Run one tool at a time during initial debugging, for example:

    python3 external_baselines/run_external_baselines.py \
      --k 4 --seed 1 --batch-size 4 --tools flash --warmups 0 --repeats 1 \
      --out-dir output/external-baselines-debug/flash

Do not start the full matrix until all tool statuses and semantic checks have
been reviewed for the k=4 smoke run. The adapter unit tests can be run first:

    python3 -m unittest external_baselines.test_exporters external_baselines.test_tulkun_snapshot

## 3. Update protocols and comparability

### Flash: atomic loop-presence checks

The adapter uses the pinned Flash InverseModel API. For batches without
rule replacements, all insertions/deletions in the original DSRVM batch are
submitted through one miniBatch call. The pinned InverseModel implementation
inserts rules into its per-device overlap index before removing deleted rules.
For a replacement with the same prefix and priority, this ordering can cause
the deletion phase to see the replacement as an equal-priority overlap and
omit the old-action withdrawal. The adapter therefore handles any
replacement-containing logical batch in two internal phases: withdraw all
deleted/old rules, then install all inserted/replacement rules. No detector or
checker runs between these phases; correctness is checked only after the
entire original batch is installed. Both phases are included in the reported
batch maintenance and update-to-verdict time. This adapter-specific handling
does not change the pinned upstream source.

After the complete batch, the adapter invokes Flash's native CE2D
EarlyDetector on the devices touched by that batch, with its single-thread
mode enabled. A fresh detector is created for each RQ2 batch because the
pinned detector's closed-device set is monotonic within an epoch. Untouched
devices are seeded as already closed and touched devices are passed as newly
closed. The pinned detector keeps that set private, so the adapter seeds it
reflectively without modifying the vendored Flash source. This is an adapter
to Flash's pinned epoch semantics, not an upstream command-line mode. The
resulting native incremental detection timing is reported as update-to-verdict.

Separately, the adapter runs a fresh predicate-labelled
PropertyChecker.checkLoop traversal after each batch. This full-snapshot
boolean is an oracle used to validate the state against DSRVM's
incremental-safe-set and incremental-fec per-class loop verdicts collapsed to
the same boolean. The full scan's time is recorded separately and is not used
as Flash's native early-detection latency. Detailed cycle witnesses and
per-class counts are not claimed to be equivalent.

### Archived Tulkun diagnostic: endpoint-pair reachability (excluded from active baselines)

**Retirement decision:** Tulkun is not included in the active comparison set or
full matrix. The v4 ingress-only smoke logs contain exactly 56 unique results
per run, with no runtime exceptions or rejected updates, but 14 endpoint pairs
disagree with DSRVM across all three repeats. A separate clean final-FIB run
matches all 56 pairs. This reproducible live/static discrepancy fails the
correctness gate. The following notes preserve the adapter and repair history;
they do not authorize use of Tulkun timings or correctness claims.


The runner translates each original rule change into Tulkun-compatible
sequential primitives and supplies the exact same derived event stream to
DSRVM. It avoids Tulkun's native `modify` command in the pinned revision:
`Device.modifyRule` removes the old rule from the device's rule lookup list,
but does not add the replacement back. A subsequent modification of the same
rule is rejected as nonexistent.

The pinned text parser also does not encode an output port named `drop` as a
DROP action. A line such as `fw 0 0 drop` is parsed as an `ALL` forwarding
action whose next-hop port is literally `drop`; it is not
`ForwardAction.getNullAction()`. The adapter therefore omits the explicit
default-rule line and lets Tulkun's `Device.readRules()` synthesize its real
implicit DROP default. For this workload, whose forwarding rules are exact
destination /24s over that default, a replacement with `out=null` is
represented by deleting the specific route and falling through to implicit
DROP. Restoring from that absent state is one insert. A route-to-route change
uses delete followed by insert. The resulting trace has 26 primitive events
for this k=4 smoke workload, and DSRVM is checked after those same
intermediate states. This workaround does not alter the vendored upstream
source.

The generated DPVNet contains ordered pairs of edge switches only. Each
destination edge is associated with the /24 prefix represented by that edge.
The query uses Tulkun Planner's published path condition (exists >= 1, path
length <= shortest+2). This follows its public evaluation convention; it is
not a general all-path, all-packet-header equivalence test. The runner compares
the final Tulkun pair results with DSRVM endpoint-pair reachability for the
corresponding destination /24.

The pinned upstream revision has two relevant update-path concerns. First,
asynchronous propagation can dereference a missing null-action CIB collection.
Second, its prefix trie records inserted rules but is not updated when
`Device.identifyChangesDelete()` removes a rule from the active rule list.
Reinserting the same prefix can therefore consult stale deleted rules. The
v2 patch added trie removal on deletion, but the v2 smoke run still showed
14 discrepancies in the merged last-emitted incremental log. That output
cannot be treated as one coherent final snapshot because Tulkun re-emits only
invariants affected by each update.

The v4 patch
`patches/tulkun-compatibility-v4.patch` retains the null-CIB guard and
prefix-trie removal, and replaces the invalid v3 all-node reporting sweep with
an ingress-only final snapshot. The v3 smoke log contained 1,472 invariant
lines for 56 endpoint-pair queries because internal nodes were included; three
last-record values disagreed with DSRVM even though the independent static
final-FIB check matched. Those v3 values are not valid endpoint-level
snapshot results.

The v4 patch adds `Node.showIngressResult()`, which rejects non-ingress nodes
and checks that the ingress node has a current result and has received all
successor results. `SimulationRunner.showIngressResults()` iterates only
`Device.srcNodes`, the nodes marked ingress during graph construction.
After the final primitive update, `IncrementalEvaluator` waits for pending
tasks and emits the markers
`DSRVM_FINAL_INCREMENTAL_SNAPSHOT_BEGIN` and
`DSRVM_FINAL_INCREMENTAL_SNAPSHOT_END`, along with
`DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT`. The current generated
edge-to-edge workload has one ingress result per ordered endpoint-pair query.

The runner requires exactly one invariant result for each expected ordered
endpoint pair. Its strict parser rejects duplicate, missing, malformed, or
unexpected records, checks marker order and the ingress count, and applies
the same one-record-per-pair validation to the static snapshot. Result-cache
refresh does not modify forwarding rules; the measured final sweep is
excluded from per-update timing.

Apply and build v4 using `patch_tulkun_v4_local.sh`. It verifies the pinned
upstream revision, creates timestamped source backups under
`vendor/tulkun/.dsrvm-backups/`, applies the patch, builds the JAR, and leaves
the patched Java sources in place for inspection. The runner verifies the
v4 patch marker and SHA-256 before executing Tulkun. Restore the latest source
backup with `bash patch_tulkun_v4_local.sh --restore-latest`; rebuild after
any source or patch change.

The exporter also writes the fully derived final FIB under `rule_final/`.
The runner performs a separate `BurstEvaluator` (`bs`) verification over
that FIB from a clean verifier instance. The `live_incremental_final_snapshot`
comparison validates the live incremental state; `final_static_fib`
independently validates the final FIB translation. Both must match DSRVM on
all endpoint pairs for a full correctness pass. The static check's runtime
is diagnostic only and is excluded from incremental performance measurements.

The runner captures asynchronous task exceptions and rejected-update
warnings from stderr. A complete smoke run requires all expected primitive
events, exactly one ingress result for every ordered pair in the warmup and
each measured repeat, stable results across repeats, all per-event task times,
a complete static snapshot, no asynchronous exceptions or rejected-update
warnings, and matching live and static final-state results.

Tulkun is excluded from active correctness and performance comparisons. The v4 smoke run produced 14/56 live incremental mismatches in every measured repeat, although the independent clean final-FIB check matched 56/56. Its timing is retained only in the diagnostic smoke artifacts and must not be used in the article.

### APKeep: sequential primitive loop detection

APKeep's public text input supports add/remove rules, but not one atomic
replace command. The adapter therefore expands each DSRVM replacement into a
withdrawal and an installation, each submitted and checked separately. DSRVM
is run on that same primitive event stream for the timing reference.

The crafted loop insertion is ordered to avoid transient same-link U-turns.
APKeep's checker excludes forwarding back out of the ingress port, whereas
the current DSRVM forwarding abstraction does not represent the ingress port
in its state. Such intermediate states would therefore be classified
differently despite not being part of the intended multi-switch cycle. The
workload first redirects edge-0-1, then agg-0-0, and finally installs
edge-0-0's rule to close the four-switch cycle. Loop removal performs the
inverse-safe sequence: remove that final rule first, then restore the two
original next hops.

APKeep's public evaluator exposes loop witnesses discovered during the current
update's affected-region checks. It does not expose a resettable complete
full-network current-loop snapshot verdict. Consequently the runner reports
APKeep's native update/property times and affected-update witness counts, but
does not compare those counts to DSRVM/Flash full-snapshot loop booleans or use
them for a full-snapshot speed ranking.

## 4. Metrics and controls

For each external tool the runner performs the requested warmups and measured
fresh-process repetitions. It records process wall time, 10 ms sampled
process-tree RSS, native per-snapshot/per-event times where exposed, and raw
stdout/stderr. DSRVM is run with one worker and the same derived workload,
using incremental-safe-set and incremental-fec with the selected FEC threshold.

The runner sets BLAS/OpenMP-related thread environment variables to one. It
does not change CPU frequency, hypervisor scheduling, or other host-level
settings. Keep the VM, CPU quota, heap limits, and background load stable
across the full matrix, and record any changes in experiment notes.

Sampled RSS is approximate and can miss short-lived peaks. Prefer repeated
runs and report the sampling method.

## 5. Matrix

After the k=4 smoke run passes its relevant semantic checks, a suggested
matrix is k in 4, 8, 16 and seeds 1 through 5. Keep batch-size fixed unless
the research question explicitly studies it:

    bash external_baselines/run_external_baseline_matrix.sh

The matrix wrapper defaults to k=4,8,16 and seeds 1 through 5. Its values can
be overridden through K_VALUES, SEEDS, BATCH_SIZE, WARMUPS, REPEATS, TOOLS,
JAVA_HEAP, and TIMEOUT environment variables. For example, use TOOLS=flash to
run only the Flash loop comparison.

Each tuple has a separate output directory, so the JSON summaries are not
overwritten by subsequent k/seed runs.

## 6. Interpretation

A run is not automatically a valid performance comparison merely because a
baseline process exits successfully. Check the validation status in
external-baseline-results.json first. Flash may be marked mismatch
or inconclusive; investigate the specific snapshot differences before
including timing rows in a paper. APKeep is explicitly scope-limited. Tulkun is
excluded from active runs; its v4 diagnostic run failed the live correctness
gate and its timings are not paper evidence.

These adapters are an experimental integration layer over pinned public
interfaces. They do not modify the vendored upstream algorithms. Preserve the
raw logs, generated workload JSON, pinned revisions, and exact environment
alongside any results used for publication.


## 7. Reproducible report generation

Use [REPORTING.md](REPORTING.md):

    python external_baselines/generate_external_baseline_report.py

The script reads JSON results from output/external-baselines/ and generates CSV, Markdown, LaTeX tables, SVG plots, a methodology diagram, and a machine-readable audit summary. It preserves the atomic Flash, primitive APKeep, DSRVM update-to-verdict, process-tree RSS, and Python/JVM warm-up distinctions. It also scans measured Flash logs for DEBUG_CYCLE diagnostics.
