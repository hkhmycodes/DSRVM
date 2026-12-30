# Running DSRVM Experiment 2

Experiment 2 contains matched local runs for reachability and loop verification, along with [published results](published_results.md) from earlier papers and artifacts.

- [Source-level incremental results](selective_results.md) record safe sets and compare them with interval-level verification and the full rebuild.
- [Cumulative verification results](cumulative_results.md) compare the online DSRVM engine with its symbolic rebuild and the matched active Flash and APKeep runs.
- [Track A baseline](track_a_results.md) records reachability on two synthetic topologies.
- [Track B baseline](track_b_results.md) records loop verification on a controlled update stream and an Internet2 projection.
- [Matched FEC baseline comparison](FEC_BASELINE_COMPARISON.md) defines the exact in-repository baselines, fairness checks, and workloads for testing where adaptive FEC can win.

The [incremental algorithm guide](incremental_algorithm.md) explains how to compute and inspect each safe set.

## Matched FEC baseline matrix

The current FEC evaluation has matched in-repository implementations for full rebuild, incremental interval verification, incremental Safe-Set verification, the frozen cached-successor FEC implementation, and the proposed hybrid. The primary non-FEC comparison is incremental Safe-Set because it already performs selective source re-verification without the proposed FEC representation.

From this directory, run the fresh-process matrix and validate its output:

```bash
bash run_fec_baseline_matrix.sh
python3 summarize_fec_baseline_matrix.py --input-dir output/fec-baseline-matrix/classes-1-batch-4
```

To stress the proposed aggregation regime, use PREFIXES_PER_EDGE=2, 4, or 8. This subdivides destination prefixes while keeping topology and forwarding next-hop choices unchanged. Vary BATCH_SIZE separately to test update locality. The summary tool rejects workload-hash or snapshot-verdict mismatches. Active APKeep and Flash comparisons remain a separate artifact-adapter layer; Tulkun is archived and excluded after failing the live incremental correctness check.

## 1. Run DSRVM

Use Linux with Python 3.9 or later and the extracted `exp1/` folder next to `exp2/`. Run commands from the workspace root. DSRVM uses the Python standard library.

```bash
mkdir -p exp2/output
export PYTHONDONTWRITEBYTECODE=1

python3 exp2/benchmark.py exp2/smoke.json --track reach > exp2/output/smoke-reach.json
python3 exp2/benchmark.py exp2/smoke.json --track loop > exp2/output/smoke-loop.json
```

Track A records ordered device pairs with a forwarding path for each IPv4 interval. Self-pairs are omitted. Track B records the source devices whose trajectories eventually enter a loop for each interval. For the smoke workload, every packet initially follows an acyclic path. The first update installs a loop between A and B for `128.0.0.0/1`. The next replaces the loop action with a drop. The last removes the more-specific rule and restores the initial forwarding.

The default engine maintains the current IPv4 interval partition and forwarding relation across updates. It resolves longest-prefix matches per device and uses the lower rule ID for ties. An insertion, withdrawal, or replacement recomputes only the affected device and address ranges. For a changed interval, the engine walks backward from changed next hops through the old and new forwarding graphs. It reverifies those sources and reuses cached verdicts for other sources. Intervals whose forwarding actions are unchanged retain their graph verdicts. Destination-based single-table, single-next-hop forwarding with unchanged headers is the supported fragment. Use `--engine interval` to recheck whole changed intervals or `--engine rebuild` to rerun the original symbolic implementation.

Generate small fat-tree workloads and measure each track in a separate process.

```bash
for k in 2 4; do
  python3 exp2/fat_tree.py --k "$k" > "exp2/output/fat-tree-$k.json"
  for track in reach loop; do
    python3 exp2/benchmark.py "exp2/output/fat-tree-$k.json" --track "$track" \
      --warmups 1 --repeats 5 > "exp2/output/fat-tree-$k-$track.json"
  done
done
```

The generator chooses one shortest-path next hop per device and destination and then withdraws and reinstalls selected rules. It produces ordinary rule updates. The three-device smoke test exercises a known loop and drop. Increase `k` gradually when measuring the symbolic rebuild, where polynomial expansion can dominate the runtime. Use a fixed timeout across tools and report any timeouts.

For a converted public workload, use the same structure as [smoke.json](smoke.json).

- `devices` lists unique device names. Each directed link has `src`, `port`, and `dst`. An output port has one next hop.
- `rules` holds the initial snapshot. Each rule has a nonnegative integer `id`, a `device`, a canonical IPv4 CIDR `prefix`, and an `out` port. Set `out` to `null` for a drop.
- `updates` is ordered. An `add` or `replace` has the full `rule` object. A `remove` has an `id`. A replacement keeps its rule ID.
- During conversion, record what you do with multipath rules, non-destination matches, external egress, and rewrites. Keep counts of affected rules and use the exact same projected forwarding state across tools.

## 2. Run the public baselines

Use a machine with access to GitHub, artifact downloads, and Maven Central. Use the JDK specified by each artifact and confirm it with `java -version` and `mvn -version` before building. Run the following in a fresh workspace checkout or use existing clones at the same paths. Preserve the revision files and logs.

```bash
mkdir -p exp2/vendor exp2/output
git clone https://github.com/XJTU-NetVerify/apkeep.git exp2/vendor/apkeep
git clone --branch sigcomm22-artifact https://github.com/snlab/flash.git exp2/vendor/flash
for tool in apkeep flash; do
  git -C "exp2/vendor/$tool" rev-parse HEAD > "exp2/output/$tool.commit"
done
```

### APKeep for Track B

Use JDK 11 and Maven 3.9.6 as documented by the upstream project. The upstream Stanford reproduction includes ACLs. The no-ACL variant isolates forwarding more closely but can still contain VLANs or multi-next-hop topology. The APKeep CLI can dump loop witnesses. [APKeep README](https://github.com/XJTU-NetVerify/apkeep) · [APKeep dataset formats](https://github.com/XJTU-NetVerify/apkeep/tree/main/networks)

```bash
(
  cd exp2/vendor/apkeep || exit 1
  # The JDD dependency is published as lowercase "jdd" in Maven Central.
  sed -i 's|<artifactId>JDD</artifactId>|<artifactId>jdd</artifactId>|' pom.xml
  mvn -Dmaven.compiler.release=11 package
)
java -jar exp2/vendor/apkeep/target/apkeep-1.0.0.jar
```

At the APKeep prompt, enter the following. Save the console output as `exp2/output/apkeep-stanford.log` if you need a record. The paths assume you started the CLI from the workspace root.

```text
init exp2/vendor/apkeep/networks/stanford
update
dump loops
```

To run the same small workload as DSRVM on APKeep, export it into a new directory.

```bash
python3 exp2/export_apkeep.py exp2/smoke.json exp2/output/apkeep-smoke
java -jar exp2/vendor/apkeep/target/apkeep-1.0.0.jar
```

```text
init exp2/output/apkeep-smoke
update exp2/output/apkeep-smoke/initial
dump loops
update exp2/output/apkeep-smoke/event-000001
dump loops
update exp2/output/apkeep-smoke/event-000002
dump loops
update exp2/output/apkeep-smoke/event-000003
dump loops
```

The exporter emits APKeep text based on its documented topology and forwarding-rule examples. It represents a drop using a port with no neighbor. APKeep replaces a rule using a withdrawal and insertion. Treat that pair as one update and inspect the end state for a comparison with an atomic DSRVM replacement. Check whether `dump loops` reports current loops or cached findings in your pinned build before using its output for verdicts. The exporter was tested on its generated files locally. The Java smoke run could not be verified in this workspace.

### Flash for Tracks A and B

Use JDK 17 and Maven 3.8 or newer. The commands below use the installed JDK and Maven. They build the JAR with the current assembly goal. Flash generates LNet1 in code for all-pairs ToR reachability. The I2 loop evaluation needs the external dataset under `dataset/I2/`. If the upstream dataset repository requires authentication, obtain the artifact dataset from its maintainers before running the I2 workload. Flash's early-detection mode reasons about partial update arrivals, so match the checked snapshot boundaries before comparing its verdicts to DSRVM. [Flash artifact instructions](https://github.com/snlab/flash/tree/sigcomm22-artifact)

```bash
(
  cd exp2/vendor/flash || exit 1
  mvn package assembly:single &&
  cp target/flash-public-1.0-SNAPSHOT-jar-with-dependencies.jar flash.jar &&
  python3 -m venv .venv &&
  .venv/bin/python -m pip install matplotlib seaborn &&
  .venv/bin/python evaluator -e LNet1AllPair > ../../output/flash-lnet1-reach.log
)

# Run after obtaining the I2 files described above.
(
  cd exp2/vendor/flash || exit 1
  .venv/bin/python evaluator -e I2LongTail > ../../output/flash-i2-loop.log
)
```

The artifact also writes figures under its own `output/` folder. Preserve the raw timing output and note whether it covers one verifier partition or the whole network.

### Archived Tulkun Track A artifact notes (not an active baseline)

This section preserves instructions for the earlier standalone Track A artifact experiment. Tulkun is not part of the current active external-baseline setup or comparison runner; the active setup script does not clone it.


Use JDK 8 for the simulator, Python 3.9 or later for the planner, and Maven 3.9 or later if building from source. The build tool itself may require a newer Java runtime. Use the packaged JAR for a first native run if it is available in the checkout. The planner builds the DPVNet model for Internet2. [Tulkun artifact instructions](https://github.com/sngroup-xmu/ddpv-public)

```bash
(
  cd exp2/vendor/tulkun || exit 1
  python3 -m venv .venv &&
  .venv/bin/python -m pip install -r scripts/requirements.txt &&
  (cd scripts && ../.venv/bin/python gen_DPVNet.py i2) &&
  mvn package &&
  java -jar Tulkun.jar bs i2 -t 5 --show_result > ../../output/tulkun-i2-burst.log &&
  java -jar Tulkun.jar is i2 --show_result > ../../output/tulkun-i2-incremental.log
)
```

If using the checked-in JAR, omit `mvn package` and substitute `Tulkun-1.0.0.jar` after confirming the path. Measure planner time separately from simulator time and record both. The simulator models distributed verification on one machine.

## 3. Compare matching runs

Use the same canonical workload JSON for all tools on each track. For Flash, supply the matching topology, prefix updates, and verification query through the artifact's dataset or input interface. For the active external comparison, provide the matching topology, packet-space input, and verification scope for each supported tool. Use the common set of participating endpoint devices and packet classes where the tool exposes equivalent semantics. Record any reduced query scope or unavailable verdict metric. The archived Tulkun artifacts are not included in the current comparisons.

For verdict comparison, export the baseline observations to JSON with a `tool`, the same `track`, the SHA-256 of the common workload bytes as `workload_sha256`, and `verdicts`. For each initial or post-update snapshot, use one array of disjoint ranges that together cover IPv4 from 0 to 4294967296. Each range contains integer `start`, integer `end_exclusive`, and sorted `observations`. Reachability observations are sorted pairs of source and destination names. Loop observations are sorted source names whose forwarding enters a loop. Merge adjacent ranges with equal observations. The comparator expects this common format. Native logs need a dataset-specific export or manual conversion for small cases.

```bash
sha256sum exp2/smoke.json
python3 exp2/compare.py exp2/output/smoke-loop.json exp2/output/apkeep-smoke-verdicts.json
```

The comparison prints the differing snapshot indices and exits with status 1 if any differ. The baseline verdict JSON in the command is the output you export from the real APKeep run.

Record each tool's version and commit, topology and rule counts, event count, CPU allocation, JVM options, and warmup and repetition counts. Compare these metrics on matching workloads.

| Metric | Measurement |
| --- | --- |
| Model construction | Start after parsing. Include DSRVM packet classes in model cost. Historical Tulkun planning time is excluded from the active comparison. |
| Initial snapshot verification | Start at model completion and end when the required observations are available. |
| Update-to-verdict latency | Start on delivery of an update to the tool and end at its verdict. Use matching event or batch boundaries. Report median, p95 and p99. |
| Memory | Use peak RSS across the same process boundary. DSRVM reports peak RSS for its Python process, including warmups, parsed input, and retained results. For a tool with multiple processes, use the same accounting method. |
| Capability | Record the outcome and artifact command for each exercised property. Record properties with no accessible interface as unexposed. |

The runner saves timing for every step and calculates percentiles for updates across measured repetitions. It performs verification and constructs verdict observations inside the measured interval. JSON printing is outside it. Run the supplemental capability checks from §4.2 separately. Test loop freedom, waypoint constraints, blackholes, link failure, table-miss behavior, rewrites, local constraints, DFA trace constraints, and local and trace witnesses through each tool's own public interface. The Experiment 1 harness contains DSRVM checks for several of those features. This destination-prefix runner measures reachability and loops.

Use [published_results.md](published_results.md) for prior measurements. The starter code and commands do not produce a same-host baseline ranking by themselves.

---

## Updated fat-tree RQ2 experiment

See [`RQ2_DESIGN_AND_PROTOCOL.md`](RQ2_DESIGN_AND_PROTOCOL.md) for the revised research questions, fat-tree workload, update-batch design, correctness gate, metrics, external baseline requirements, and Mininet follow-on.

Run the implemented DSRVM architecture ablation with:

```bash
python3 -m unittest discover -s exp2 -p 'test*.py' -v
python3 exp2/run_rq2.py --k 4 --batch-size 4 --seed 1 \
  --workers 1 2 4 --warmups 2 --repeats 10
```

The runner compares full rebuild, interval incremental, and Safe-Set incremental modes. Each supports serial execution (`--workers 1`) and persistent process-worker execution (`--workers 2 4 8`). It writes workload, raw timings, sampled process-tree memory, per-batch impact statistics, and a summary. Every snapshot is checked against an independent graph walk.

The current process-pool decomposition is implemented for measurement, not asserted to be faster. The preliminary smoke matrix shows coordination/serialization overhead at the tested sizes; use the full k/batch/seed matrix to quantify the break-even point before making any parallel-speedup claim. The external-baseline adapters and runner are now provided under external_baselines; their fairness constraints are documented separately.

## 3. Plot the isolated FEC matrix

The reproducible plotting script for the k=4, 8, and 16 isolated FEC
experiments is [plot_fec_results.py](plot_fec_results.py). It validates the
matched cached/hybrid workloads and verdicts before generating latency,
tail-latency, memory, update-phase, seed-variation, and FEC-coverage plots,
plus a conceptual architecture diagram. It exports the plotted values to CSV.

From this directory:

```bash
python3 -m pip install -r requirements-plot.txt
python3 plot_fec_results.py
```

See [PLOTS_AND_REGENERATION.md](output/fec-direct-successor-isolated/PLOTS_AND_REGENERATION.md)
for generated figure names, output paths, and interpretation cautions.


## Active external baseline comparison (APKeep and Flash)

The external comparison runner and deterministic workload exporters are in [external_baselines/](external_baselines/). Read [COMPARISON_PROTOCOL.md](external_baselines/COMPARISON_PROTOCOL.md) before interpreting results. The active set is Flash atomic loop checking and APKeep affected-update loop witnesses; these expose different verification scopes and are reported separately. Tulkun is excluded following a reproducible 14/56 live incremental mismatch in the v4 smoke test, despite a 56/56 clean static final-FIB match. Its patch and logs are retained as an archived diagnostic investigation.

Run exporter tests and a k=4 smoke comparison from this directory:

```bash
python3 -m unittest external_baselines.test_exporters external_baselines.test_tulkun_snapshot -v
python3 external_baselines/run_external_baselines.py --k 4 --seed 1 --batch-size 4 --warmups 1 --repeats 3
```

Only proceed to the full matrix after reviewing the correctness-validation statuses in the generated JSON and summary. The full matrix driver is [run_external_baseline_matrix.sh](external_baselines/run_external_baseline_matrix.sh).
