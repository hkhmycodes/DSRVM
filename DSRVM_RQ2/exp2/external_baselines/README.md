# Pinned external verifier sources

This directory documents the active APKeep and Flash baselines plus a retained Tulkun diagnostic investigation. Only APKeep and Flash are part of the active comparison. The full upstream repositories are **not copied into DSRVM**. Active sources are cloned locally into `../vendor/` by `setup_external_baselines.sh`, at fixed commits.

For the complete chronological account of the Tulkun source findings, adapter workarounds, v1–v4 smoke runs, remaining mismatches, retirement rationale, and suggested paper wording, see [TULKUN_BASELINE_RETIREMENT.md](TULKUN_BASELINE_RETIREMENT.md).

## Immutable source revisions

| Tool | Upstream repository | Ref used | Pinned commit | Upstream license | Status |
|---|---|---|---|---|
| APKeep | https://github.com/XJTU-NetVerify/apkeep | `main` | `7b71bff46f247ca623d39ccab65c03c0ec01cb6b` | MIT | Active baseline |
| Flash | https://github.com/snlab/flash | `sigcomm22-artifact` | `b22993080047daaa3ab8cf8b21ad665b5a10dc86` | GPL-2.0 | Active baseline |
| Tulkun | https://github.com/sngroup-xmu/ddpv-public | `main` | `e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326` | GPL-3.0 | Archived; excluded |

The active APKeep and Flash commits are pinned so upstream changes cannot silently alter results. Tulkun's pin is retained only to make the diagnostic patch and smoke artifacts reproducible; Tulkun is not an active baseline.

For Flash, the pinned artifact POM only lists the assembly plugin under `pluginManagement`, and its old `assembly:assembly` invocation is not supported by Assembly Plugin 3.x. The build helper therefore makes a temporary local POM edit that activates `assembly:single` in the `package` phase (with the upstream `jar-with-dependencies` descriptor and `org.snlab.evaluation.Main` manifest entry). It restores the exact pinned POM on success or failure. This is a build compatibility adjustment only; it does not modify the pinned upstream source or change Flash's verification algorithm.

## Install the source checkouts on the VM

From `DSRVM_RQ2/exp2`:

```bash
bash setup_external_baselines.sh
```

The repositories will appear at:

```text
vendor/apkeep/
vendor/flash/
```

These directories are ignored by Git. DSRVM stores only the bootstrap scripts, source pins, adapters, and experiment outputs. The original upstream source and license files remain in each checkout. The archived Tulkun checkout is not cloned by the active setup script.

## Build the upstream programs

Install Git, Maven, the JDKs, and Python locally first. The build helper does not run `apt`, change system profiles, or install Java system-wide.

Documented upstream environments:

| Project | Java | Other requirements |
|---|---|---|
| APKeep | JDK 11 (upstream tested with JDK 11) | Maven 3.9.x |
| Flash artifact | JDK 17 (POM source/target 17) | Maven 3.8+, Python 3.8+ for artifact scripts |
| Tulkun (archived diagnostic only) | JDK 8 as stated in its README; source/target 8 | Maven 3.9+, Python 3.9+ for planner |

When multiple JDKs are installed, select them explicitly:

```bash
export JAVA_HOME_APKEEP=/path/to/jdk-11
export JAVA_HOME_FLASH=/path/to/jdk-17
bash build_external_baselines.sh
```

For example, on an Ubuntu VM the paths may be under `/usr/lib/jvm/`; verify the installed names before setting them. If a variable is unset, the build helper uses the currently active Java. Flash must be built with Java 17 because its POM targets Java 17. The active build helper does not install or build Tulkun.

The APKeep build helper applies two local build-only compatibility settings: its POM's `JDD` artifact spelling is changed to Maven Central's lowercase `jdd`, and its unspecified compiler defaults are overridden to Java 8 source/target so the pinned source builds on JDK 11. Both are applied only during the local build; the original POM is restored even if Maven fails, and no upstream source file is changed. Preserve the original pinned commit in your experiment records.


### Archived Tulkun compatibility investigation (excluded from active baselines)

The pinned Tulkun revision was investigated for two update-path concerns that may affect this workload. The investigation is retained for reproducibility, but Tulkun has been removed from the active baseline set after its live incremental results failed the correctness gate.

First, asynchronous propagation can throw a `NullPointerException` when
`Node.updateByChange()` calls `addAll()` on a missing null-action CIB
collection. Its thread-pool wrapper can still return a successful process exit
code, so exit status alone is not a valid completion check.

Second, a source audit found that the prefix index in `Trie` is append-only
in the pinned source: `Trie.addAndGetAllOverlappingWith()` records inserted
rules, but `Device.identifyChangesDelete()` does not remove them from the trie.
A later insert for the same prefix can therefore consult stale deleted rules.
The v2 patch added trie removal on deletion as a defensive correction, but
the v2 smoke run still showed 14 discrepancies in the merged last-emitted
incremental log. That result did not establish whether the live final state
was wrong, because Tulkun does not re-emit every invariant after every update.

DSRVM carries the combined patch
`patches/tulkun-compatibility-v4.patch`. It retains the null-CIB guard and
prefix-trie deletion maintenance, and corrects the final live-state reporting
boundary. The earlier v3 sweep called `Node.showResult()` on every internal
node. The uploaded v3 smoke logs consequently contained 1,472 invariant lines
for 56 endpoint-pair queries, including repeated and conflicting local
intermediate-node results. Those results were not a valid endpoint-level
snapshot.

The v4 patch adds `Node.showIngressResult()`. It rejects non-ingress nodes and
checks that an ingress node has a result and has received results from all of
its successor nodes before emitting its verdict. `SimulationRunner` now
iterates only over `Device.srcNodes`, which are the nodes marked as ingress
nodes during graph construction. `IncrementalEvaluator` waits for pending
tasks, emits the markers `DSRVM_FINAL_INCREMENTAL_SNAPSHOT_BEGIN` and
`DSRVM_FINAL_INCREMENTAL_SNAPSHOT_END`, and reports
`DSRVM_FINAL_INCREMENTAL_SNAPSHOT_INGRESS_COUNT`. For the current
edge-to-edge workload, one ingress result is expected for each ordered
endpoint-pair query.

The Python runner requires exactly one result record for every expected
ordered pair. It rejects duplicate, missing, malformed, or unexpected
records, validates the ingress count and marker order, and applies the same
one-record-per-pair validation to the independent clean-state check. This
prevents the previous last-record-wins parser from silently hiding repeated
results. The final sweep refreshes reporting caches but does not modify
forwarding rules; its measured time is excluded from per-update timings.

The exporter also writes the derived final FIB to `rule_final/`. After the
incremental experiment, the runner launches a separate `BurstEvaluator`
(`bs`) check over that FIB. This independently validates the final FIB
translation from a clean verifier state. Both the live incremental snapshot
and the static final-FIB check must agree with DSRVM for a full correctness
pass; the static run's runtime is diagnostic only.

Apply and build the local patch with `patch_tulkun_v4_local.sh`. The script
verifies the pinned upstream revision, saves timestamped backups under
`vendor/tulkun/.dsrvm-backups/`, applies the patch, builds with Maven, and
leaves the five patched Java sources in place for inspection. The runner
checks the marker under `vendor/tulkun/target/`, including the pinned
revision and exact patch SHA-256. Use
`bash patch_tulkun_v4_local.sh --restore-latest` to restore the latest
backed-up source files; rebuild after any source or patch change.

This is an explicitly documented local compatibility build, not an upstream
Tulkun release or an unmodified-upstream measurement. Preserve the patch file,
its SHA-256, the upstream pin, the generated JAR, the local build environment,
and the regression-test outputs with any results used in a paper.


### Tulkun repeated-modify and DROP representation workarounds

The pinned `Device.modifyRule` implementation removes the old rule from its
device rule lookup list, but does not add the replacement back. A later
modification of the same rule is then rejected as nonexistent. The adapter
therefore avoids native `modify` and expands route-to-route changes into a
separately checked `delete` followed by `insert`.

The pinned text parser also does not encode an output port named `drop` as a
DROP action. A line such as `fw 0 0 drop` is parsed as `ForwardType.ALL`
with a fake output port named `drop`, not Tulkun's actual
`ForwardType.DROP`. The corrected adapter omits explicit default-drop lines
so `Device.readRules()` creates the native implicit DROP default. For this
workload's exact destination /24 rules, a transition to `out=null` is
represented by deleting that specific route; restoring the route is an
insert. Route-to-route changes remain delete then insert. DSRVM receives the
identical derived primitive trace, including intermediate states.

The v2 smoke completed all 26 primitive events with 56 unique last-emitted
pair keys per repeat and no rejected-update warnings or asynchronous
exceptions. Its merged incremental-log output differed from DSRVM on 14 pairs,
but those values represented different sequence positions rather than one
final snapshot. The v3 sweep exposed an all-node reporting mistake: it emitted
1,472 lines for 56 endpoint-pair keys and is invalid as a final snapshot.

The v4 smoke run completed all 26 primitive events across one warmup and
three measured repeats. Every run emitted exactly 56 ingress verdicts, with
stable results, no malformed/duplicate/missing records, no asynchronous
runtime exceptions, and no rejected-update warnings. However, the live
incremental comparison disagreed with DSRVM on 14 of 56 endpoint pairs in
every repeat. The independent clean-state `BurstEvaluator` check matched all
56 pairs. This persistent live/static discrepancy means the current Tulkun
integration does not pass the required correctness gate for this workload.
Tulkun is therefore excluded from all active baseline matrices, correctness
claims, and performance comparisons. Its timings must not be used in the
article.

The source patch, local build script, regression tests, and v1-v4 smoke
artifacts are retained as diagnostic research material. They document the
investigation and its unresolved result; they do not establish that the
upstream incremental verifier has been repaired or validated. The active
setup/build scripts no longer clone or build Tulkun.

## Existing integration status

- APKeep's primitive update adapter has passed its k=4 smoke check. Its witnesses remain affected-update scoped, not full-network snapshot verdicts.
- Flash's k=4 injected-loop smoke check matches both DSRVM engines across all seven snapshots. Tulkun is excluded after the v4 smoke run produced 14/56 stable live incremental mismatches despite a 56/56 clean static final-FIB match.
- Cloning or building a tool does not establish a fair comparison. Each adapter must preserve the same topology, forwarding decisions, packet-class scope, event boundaries, and expected verdicts. Unsupported constructs and excluded measurements must be reported explicitly.
- Do not compare APKeep's per-rule checking directly with DSRVM's atomic four-rule transaction timing. Use a separate sequential-update experiment for APKeep, and retain an atomic-batch experiment only where the external tool exposes equivalent batch semantics.
- Flash's consistency/early-detection experiments should be reported as a separate experiment unless a matching consistency model and snapshot boundary are implemented for the other tools.

## Upstream launch documentation

- APKeep: https://github.com/XJTU-NetVerify/apkeep
- Flash SIGCOMM 2022 artifact: https://github.com/snlab/flash/tree/sigcomm22-artifact
- Tulkun: https://github.com/sngroup-xmu/ddpv-public

Read the upstream README and license in each checkout before modifying or redistributing its code.
