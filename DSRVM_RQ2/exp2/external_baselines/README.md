# Pinned external verifier sources

This directory documents the upstream source checkouts used for the DSRVM external-baseline experiments. The full upstream repositories are **not copied into DSRVM**. They are cloned locally into `../vendor/` by `setup_external_baselines.sh`, at fixed commits.

## Immutable source revisions

| Tool | Upstream repository | Ref used | Pinned commit | Upstream license |
|---|---|---|---|---|
| APKeep | https://github.com/XJTU-NetVerify/apkeep | `main` | `7b71bff46f247ca623d39ccab65c03c0ec01cb6b` | MIT |
| Flash | https://github.com/snlab/flash | `sigcomm22-artifact` | `b22993080047daaa3ab8cf8b21ad665b5a10dc86` | GPL-2.0 |
| Tulkun | https://github.com/sngroup-xmu/ddpv-public | `main` | `e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326` | GPL-3.0 |

The commits are pinned so that subsequent upstream branch changes do not silently alter the baseline. Update a pin only as an explicit experiment change, then record the new commit and rebuild all relevant results.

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
vendor/tulkun/
```

These directories are ignored by Git. DSRVM stores only the bootstrap scripts, source pins, adapters, and experiment outputs. The original upstream source and license files remain in each checkout.

## Build the upstream programs

Install Git, Maven, the JDKs, and Python locally first. The build helper does not run `apt`, change system profiles, or install Java system-wide.

Documented upstream environments:

| Project | Java | Other requirements |
|---|---|---|
| APKeep | JDK 11 (upstream tested with JDK 11) | Maven 3.9.x |
| Flash artifact | JDK 17 (POM source/target 17) | Maven 3.8+, Python 3.8+ for artifact scripts |
| Tulkun | JDK 8 as stated in its README; source/target 8 | Maven 3.9+, Python 3.9+ for planner |

When multiple JDKs are installed, select them explicitly:

```bash
export JAVA_HOME_APKEEP=/path/to/jdk-11
export JAVA_HOME_FLASH=/path/to/jdk-17
export JAVA_HOME_TULKUN=/path/to/jdk-8
bash build_external_baselines.sh
```

For example, on an Ubuntu VM the paths may be under `/usr/lib/jvm/`; verify the installed names before setting them. If a variable is unset, the build helper uses the currently active Java. Flash must be built with Java 17 because its POM targets Java 17. The build helper creates Tulkun's Python virtual environment at `vendor/tulkun/.venv`.

The APKeep build helper applies two local build-only compatibility settings: its POM's `JDD` artifact spelling is changed to Maven Central's lowercase `jdd`, and its unspecified compiler defaults are overridden to Java 8 source/target so the pinned source builds on JDK 11. Both are applied only during the local build; the original POM is restored even if Maven fails, and no upstream source file is changed. Preserve the original pinned commit in your experiment records.


### Tulkun compatibility patch (v4)

The pinned Tulkun revision has two update-path defects that affect this
workload.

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
exceptions. Its merged incremental-log output differed from DSRVM on 14
pairs, but those values represented different sequence positions rather than
one final snapshot. The v3 smoke then exposed the all-node reporting mistake:
its marker block contained 1,472 lines for 56 pair keys and its last-record
values disagreed on three pairs, while the clean static final-FIB check
matched. These v3 live-snapshot values are invalid and must not be used as
correctness or performance evidence. The v4 ingress-only sweep and strict
runner validation require a fresh smoke run; do not start the full matrix or
use Tulkun timings for paper-level claims until both live and static checks
match all 56 DSRVM pairs.

After the Tulkun planner environment has been installed, rebuild only Tulkun
with:

```bash
export JAVA_HOME_TULKUN=/usr/lib/jvm/java-8-openjdk-amd64
bash patch_tulkun_v4_local.sh
```

This avoids rebuilding APKeep and Flash when only Tulkun's compatibility
build needs to be refreshed.

## Existing integration status

- APKeep's primitive update adapter has passed its k=4 smoke check. Its witnesses remain affected-update scoped, not full-network snapshot verdicts.
- Flash's k=4 injected-loop smoke check matches both DSRVM engines across all seven snapshots. Tulkun's v4 ingress-only snapshot and strict result parser are implemented; the v4 k=4 smoke test is pending. The v2/v3 incremental-log outputs are diagnostic history only.
- Cloning or building a tool does not establish a fair comparison. Each adapter must preserve the same topology, forwarding decisions, packet-class scope, event boundaries, and expected verdicts. Unsupported constructs and excluded measurements must be reported explicitly.
- Do not compare APKeep's per-rule checking directly with DSRVM's atomic four-rule transaction timing. Use a separate sequential-update experiment for APKeep and Tulkun, and retain an atomic-batch experiment only where the external tool exposes equivalent batch semantics.
- Flash's consistency/early-detection experiments should be reported as a separate experiment unless a matching consistency model and snapshot boundary are implemented for the other tools.

## Upstream launch documentation

- APKeep: https://github.com/XJTU-NetVerify/apkeep
- Flash SIGCOMM 2022 artifact: https://github.com/snlab/flash/tree/sigcomm22-artifact
- Tulkun: https://github.com/sngroup-xmu/ddpv-public

Read the upstream README and license in each checkout before modifying or redistributing its code.
