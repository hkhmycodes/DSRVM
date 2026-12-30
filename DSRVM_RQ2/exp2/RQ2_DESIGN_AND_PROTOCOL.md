# Updated Experiment 2: Fat-tree evaluation of decomposable, incremental DSRVM

## 1. Research question

The previous RQ2 asked how DSRVM compares with public dataplane verifiers in verification cost and supported semantics. The revised evaluation separates that comparison into two experimentally answerable questions:

**RQ2a - execution architecture.** On fat-tree forwarding workloads, what are the correctness, latency, memory, and scaling effects of (i) full relation reconstruction, (ii) device-decomposed parallel construction, (iii) interval-level incremental maintenance, (iv) Safe-Set selective source re-verification, and (v) bit-sliced local FEC aggregation?

**RQ2b - external comparison.** On the property interfaces that can be compared without changing the public artifacts, how do the best measured DSRVM execution modes compare with Flash and APKeep?

RQ2a is implemented in this package. RQ2b uses Flash and APKeep as the active external artifacts. Tulkun was investigated with a pinned source patch but is excluded after its v4 live incremental results disagreed with the independent clean final-FIB check on 14 of 56 endpoint pairs. No external reachability baseline is currently accepted; reachability claims rely on the matched in-repository DSRVM comparisons.

## 2. What is implemented

The package adds a deterministic fat-tree workload generator, device-slice construction, process-worker execution, transaction-level update orchestration, interval incrementalism, Safe-Set selective re-verification, an independent graph-walk checker, a benchmark runner, and tests.

### Execution modes

| Mode | Relation construction / update path | Re-verification policy |
|---|---|---|
| `rebuild` | Reconstruct all device-local forwarding slices after every event batch | Recompute every packet class |
| `incremental-interval` | Retain the interval partition and update only affected device/prefix ranges | Recompute all sources in changed packet classes |
| `incremental-safe-set` | Same incremental relation maintenance, retaining old and new predecessor graphs | Recompute only sources in the old/new reverse-reachable Safe Set |
| `incremental-fec` | Per-device action FECs encoded as adaptive packet-class masks; successor-labelled edges are obtained by OR-ing action masks with the same next hop | Bit-sliced loop/reachability propagation and old/new source-class Safe-Set refresh |

The three original modes accept `--workers 1 2 4 8 ...`. One worker executes serially. More than one worker uses a persistent `ProcessPoolExecutor` for device-local slice construction/update and independent packet-class graph work. The current `incremental-fec` implementation is serial because it already batches packet classes through bit masks; it is deliberately reported with one worker and is not presented as a parallel execution result. The coordinator is responsible for partition management, merging device slices, calculating the post-batch global graph, and publishing one verdict after the whole batch.

### Bit-sliced FEC representation

For each device \(v\), the FEC engine groups packet classes by the complete local action \((u,o)\), including next hop \(u\) and output port \(o\). Each group stores a mask over current interval identifiers. For graph verification, groups are projected to successor-labelled masks by OR-ing action masks that share \(u\); this projection is valid for the current loop and reachability properties, while the full action key remains available for forwarding equivalence and audit.

Masks use an adaptive representation: a Python integer for dense memberships and a packed byte sequence of 32-bit class indices for sparse memberships. The implementation selects between them using actual Python payload-object sizes, including the action dictionary and wrappers. At each device, when the complete FEC dictionary would be larger than a compact action-ID array, the engine falls back to a per-class action table plus packed 32-bit IDs. This prevents poor local aggregation from forcing one tiny FEC object per class. The choice is made independently per device. The engine never stores a complete per-class forwarding graph; `actions_at(i)` materializes one class only for independent checking.

For a source \(s\), verification propagates class masks through the labelled graph. \(seen[v]\) records classes that have visited \(v\); incoming bits intersecting \(seen[v]\) identify source-specific cycle re-entry, while fresh bits continue along successor masks. Reachability caches are restricted to configured edge endpoints and store destination-to-class masks for each endpoint source. This avoids retaining all-device reachability pairs.

On an update, the engine first remaps memberships when prefix boundaries split, then updates only the affected device/range masks. It computes changed successor masks \(C_v\), and propagates them backwards through old and new labelled edges:

\[S_u \leftarrow S_u \cup ((S_v \cap B^{old}_{u,v}) \cup (S_v \cap B^{new}_{u,v})).\]

The result is a source-by-class safe set. Only cached source/class pairs in this closure are refreshed. A port-only change that preserves the successor changes the action FEC but does not invalidate these two graph properties. Retired boundaries merge only after all devices have identical actions in the adjacent intervals.

This implementation is scoped to the existing Experiment-2 fragment (single next hop, unchanged headers, fixed links). It is an exact representation path to test, not a claim that FEC encoding is universally smaller: sparse/dense membership structure, Python container overhead, and cache costs must be measured using process-tree RSS.

The device decomposition follows the model's structure:

\[
R_t = \bigsqcup_{v\in D} R_t^{(v)}.
\]

For the current Experiment-2 fragment, a worker calculates the output action and next hop for one device over selected IPv4 intervals. The coordinator joins those slices into one functional forwarding graph per interval. It does not claim a distributed deployment or on-switch verifier.

### Incremental and Safe-Set path

For each prefix interval, the engine maintains one forwarding action per device. A rule update introduces or retires interval boundaries as necessary. Only the affected devices and ranges have their local actions recomputed. For an interval \(I\), let \(C_I\) be the devices whose next hop changed. The selective engine uses

\[
S_I = \operatorname{Pred}^{*}(G_{old})(C_I)
      \cup \operatorname{Pred}^{*}(G_{new})(C_I),
\]

where the predecessor closure includes the changed devices. The engine recomputes loop/reachability observations only for these sources and retains cached observations for sources outside the Safe Set. The independent audit in the runner recomputes this impact set outside the timed region for all modes, so changed-source fractions can be compared without charging only one mode for audit instrumentation.

### Atomic orchestration

The workload is expressed as update batches. A batch can modify several distinct device/rule entries. All updates are applied to the in-memory rule state; affected local tables are dispatched to workers; the coordinator merges the changed slices and updates packet-class graph caches; only then is the post-batch verdict emitted. No verdict is published for a partially applied batch. Batch size one gives a single-rule update and batch sizes greater than one exercise multi-device orchestration.

## 3. Fat-tree topology and traffic model

The generator implements the standard k-ary fat-tree switch fabric for even \(k\geq4\):

| Quantity | Count |
|---|---:|
| Edge switches | \(k^2/2\) |
| Aggregation switches | \(k^2/2\) |
| Core switches | \(k^2/4\) |
| Total switches | \(5k^2/4\) |
| Attached hosts represented | \(k^3/4\) |
| Undirected switch links | \(k^3/2\) |

Each edge switch represents an attached host subnet with a distinct IPv4 `/24`. The forwarding model contains switches; reaching an edge switch is the terminal endpoint-reachability event for that subnet. The Mininet stage later instantiates actual hosts behind those edge switches.

For every destination subnet, the generator installs one deterministic shortest-path next-hop rule at every switch other than the destination edge switch. Thus, the benchmark is deliberately a common and executable fragment: single-table, destination-prefix matching, one output action per rule, unchanged headers, and fixed links. ECMP, rewrites, ACL semantics, and link-state changes are not silently mixed into this experiment; they remain separate extensions.

Suggested scale points are `k = 4, 8, 12, 16, 20`. These correspond to 20, 80, 180, 320, and 500 switches respectively. Start with the smaller points and increase only after recording memory and timeouts.

## 4. Event workloads

Each generated stream contains six atomic batches:

1. **Multi-device blackhole burst:** withdraw forwarding for `B` destination/device combinations spread across edge, aggregation, and core tiers.
2. **Restore burst:** restore those rules.
3. **Positive loop insertion:** install/modify rules on a four-switch cycle within one pod, producing a real forwarding loop for one subnet.
4. **Unrelated update during the loop:** apply a second multi-device batch on other destination subnets; the original loop must remain visible.
5. **Restore unrelated routes:** restore those unrelated rules; the original loop must still be visible.
6. **Loop removal:** restore the cycle's original forwarding state; the loop verdict must disappear.

Run at least `B = 1, 4, 8, 16`, and `32` where the topology has enough non-loop destination subnets. The four-switch loop is a positive control; the other batches vary the number of changed devices and the amount of affected packet space. The workload records the exact rule updates and a SHA-256 digest so every execution mode and external baseline can consume the same input.

## 5. Verification tasks and correctness gate

**Reachability:** all-pairs reachability among edge-switch endpoints (the attached subnets), not all intermediate switches. For every destination interval, record the reachable ordered edge-pairs.

**Loop verification:** for each destination interval, record every switch source whose trajectory enters a forwarding cycle. The positive loop batch must change the verdict, an unrelated update must not hide it, and the removal batch must clear it.

Every timed engine result is checked after timing by an independent graph walk over all packet classes and all source devices. The test suite also compares serial and parallel engine verdicts, validates the standard fat-tree counts, checks the positive loop lifecycle, and retains the earlier incremental regression tests against the symbolic DSRVM rebuild.

Acceptance criterion: zero forwarding/verdict mismatches at every initial and post-batch state. A speedup is not accepted as evidence if this semantic gate fails.

## 6. Measurements

The runner records, per engine, track, worker count, seed, and batch:

- initial construction time;
- update maintenance time;
- final verdict/materialisation time;
- update-to-verdict latency (maintenance plus verdict);
- worker-pool startup time separately;
- packet-class count, rule count, batch size, changed devices, changed intervals, Safe-Set size, and Safe-Set fraction; for FEC runs also report FEC groups, membership counts, sparse/dense mask counts, fallback-device counts, estimated FEC structure bytes, and sampled process-tree RSS;
- sampled peak RSS for the parent plus live worker processes;
- raw per-repeat, per-snapshot measurements and workload SHA-256.

The primary performance outcome is **update-to-verdict latency**, not just the time spent in the graph query. Report median, p95, and p99, but do not overinterpret p99 when the sample count is small. Also report initial construction and memory; an incremental mode must not hide expensive initialisation or retained state.

Pool creation is reported separately because a long-running controller can keep workers resident. A second end-to-end result should amortise pool startup over the measured event stream. Both steady-state and process-start costs matter.

## 7. Required run matrix

A minimum credible matrix is:

| Factor | Values |
|---|---|
| Fat-tree size | `k = 4, 8, 12, 16` (add 20 if resources permit) |
| Update batch size | `B = 1, 4, 8, 16` (and 32 on larger trees) |
| Engine | `rebuild`, `incremental-interval`, `incremental-safe-set`, `incremental-fec` |
| Worker count | `1, 2, 4, 8`, subject to available physical cores |
| Verification track | endpoint reachability, loop verification |
| Independent workload seeds | at least 5 |
| Measured repetitions | at least 10 per seed after warm-up |

Randomise engine execution order within each topology/seed block. Keep the CPU allocation fixed across worker configurations. Record CPU model, RAM, OS, Python version, worker count, CPU affinity, and all pinned baseline commits. Do not pool every update from one sequence and present it as independent: first compute per-seed summaries, then report the distribution across seeds (or use a sequence-cluster bootstrap).

### External baselines (RQ2b)

- **Reachability:** No external baseline is currently accepted. Compare the matched DSRVM execution modes and report reachability results without an external-tool speed claim.
- **Loop verification:** Flash supplies a full-snapshot boolean loop-presence comparison. APKeep supplies affected-update loop witnesses only; report its native timings and witness counts separately, not as an equivalent full-snapshot verdict or direct speed ranking.
- Pin commit SHAs and build/runtime versions. Give each tool identical topology, rule state, prefix set, update batches, and snapshot boundaries. Apply all members of a transaction before asking for the verdict. If a public artifact cannot expose an exact property or witness, record `not exposed`; do not add a private feature to its code and then call it a public-baseline result.
- Report conversion time separately and provide the conversion script. Report any dropped/flattened multipath entries, non-prefix rules, or unsupported constructs.

The active fat-tree integration is limited to the supported public interfaces above. Flash's k=4 injected-loop smoke test matches DSRVM across all seven snapshots; APKeep's primitive adapter has passed its k=4 smoke check, with its witness scope explicitly limited. Broader repeated runs are still required before paper-level external performance claims. Tulkun's diagnostic artifacts are archived and are not part of RQ2b.

## 8. Preliminary implementation check (not paper results)

The package was smoke-tested on `k=4`, `k=8`, and `k=16`, with worker counts one and multiple workers. All tested modes matched the independent graph-walk oracle after every snapshot, and the positive loop was created, preserved, and removed as intended.

The preliminary process-pool runs were slower than the serial runs at these tested sizes. This is an important implementation observation, not a result to conceal. Current Python task dispatch, process communication, and graph-cache transfer dominate the local work at these scales. The design therefore treats parallel speedup as a hypothesis to test, not an assumed contribution. A subsequent optimisation may use coarser device partitions or a compiled/native kernel, but those changes must retain the same oracle gate and be measured as a separate implementation revision.

Do not use the small smoke-run percentiles as journal evidence. They validate execution and correctness of the harness only.

## 9. Follow-on full Mininet experiment

The computational fat-tree experiment answers the control-plane scaling question. The later Mininet stage should answer a different question: whether the extracted state and predicted verdict correspond to actual packet forwarding in an emulated SDN dataplane.

A practical first Mininet topology is `k=4`: 20 Open vSwitch switches and 16 hosts (two hosts per edge switch). Install the same destination prefixes and next-hop rules represented by the workload. Use OpenFlow 1.3 and a controller or deterministic flow-installation harness. Before each measured verdict, use an OpenFlow barrier and capture a consistent switch-state version; this avoids comparing DSRVM against a partially applied transaction.

Recommended Mininet sequence:

1. Build the k=4 fat tree and install the initial rules.
2. Cross-check selected flows with `ovs-appctl ofproto/trace` and host-to-host probes.
3. Apply the same blackhole/restore batches and the loop-insert/unrelated-update/loop-remove sequence.
4. Extract flow rules and link state, feed the same event sequence to the DSRVM orchestrator, and compare verdicts with OVS traces and dataplane probes.
5. Measure event-to-verdict latency, packet loss during updates, recovery time, CPU, and memory separately from the offline benchmark.

The current Experiment-2 engine assumes fixed links. A Mininet phase that injects physical link failures must first extend and test incremental link-state updates; otherwise, restrict the initial Mininet validation to rule updates. Mininet validates implementation fidelity and dataplane correspondence; it does not replace the larger fat-tree scaling matrix.

## 10. Reproduction

From the project root:

```bash
python3 -m unittest discover -s exp2 -p 'test*.py' -v

python3 exp2/run_rq2.py --k 4 --batch-size 1 --seed 1 \
  --workers 1 --engines rebuild incremental-interval incremental-safe-set incremental-fec \
  --warmups 2 --repeats 10

python3 exp2/run_rq2.py --k 8 --batch-size 8 --seed 1 \
  --workers 1 2 4 8 --warmups 2 --repeats 10
```

For a full run, use separate output directories per `k`, batch size, and seed. Never overwrite raw result JSON. The workload file and result file are both part of the reproducibility package.
