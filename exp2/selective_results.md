# Source-level incremental verification

DSRVM reverifies only sources that can reach a changed next hop, within the packet intervals where a forwarding action changed. On the controlled and Internet2 loop workloads, this reduced median update-to-verdict latency by about 3% compared with the previous interval-level engine. On the small Track A chains, computing the safe set increased reachability update latency. All tested source-level verdicts matched the full symbolic rebuild after every update.

## Safe set

For each packet interval, let C contain the devices whose next hop changes. The safe set consists of C and its reverse-reachable ancestors in the old and new forwarding graphs. If a trajectory can differ between snapshots, its first differing step must start in C. An old and new walk share the same prefix up to that step, so any source outside the safe set follows the same trajectory and keeps its cached verdict. The loop and reachability properties observe next hops. When an output port changes and still leads to the same next hop, both observations remain valid.

The engine retains reverse edges per packet interval and updates them with the current rule event. Reachability reuses the cached result once a walk leaves the safe set. Loop verification propagates acyclic outcomes backward from changed nodes whose new successor reaches a cached acyclic outcome outside the set, including the drop sink. The remaining affected sources enter a cycle or reach a cached looping source. Rule replacements apply all changes before the safe set is computed. Unused interval boundaries can then merge.

The audit records affected address ranges, changed devices, and safe sources. The controlled loop required rechecking **4, 1, and 4** sources across its three updates. The unrelated second update touched one source in its own packet class and retained the earlier loop verdict. The Internet2 projection rechecked **1–4 of 9** sources per update, or **14 of 63** source checks across the seven affected classes.

See the [incremental algorithm guide](incremental_algorithm.md) for pseudocode, a worked example, and the audit command.

## Track B loop verification

Times are microseconds from update delivery to the current loop-prefix verdict. The two incremental engines ran in alternating order. Controlled results use 60 measured updates per tool. Internet2 results use 70, covering seven updates to a nine-device, eight-address projection. All verifiers detected, retained, and cleared the controlled loop at the expected updates. Every snapshot of the Internet2 projection was loop-free.

| Workload | Engine | Median (µs) | p95 (µs) | p99 (µs) |
| --- | --- | ---: | ---: | ---: |
| Controlled | DSRVM source-level | 28.07 | 32.47 | 43.79 |
| Controlled | DSRVM interval-level | 29.05 | 44.77 | 60.27 |
| Controlled | DSRVM symbolic rebuild | 401.96 | 495.72 | 589.72 |
| Controlled | Flash | 103.22 | 139.05 | 204.21 |
| Controlled | APKeep | 351.53 | 550.61 | 740.92 |
| Internet2 projection | DSRVM source-level | 19.00 | 25.28 | 44.70 |
| Internet2 projection | DSRVM interval-level | 19.62 | 22.91 | 37.50 |
| Internet2 projection | DSRVM symbolic rebuild | 334,633.39 | 358,784.42 | 408,000.38 |
| Internet2 projection | Flash | 132.28 | 191.43 | 314.13 |
| Internet2 projection | APKeep | 205.61 | 386.70 | 487.75 |

## Track A reachability

The two DSRVM engines agreed with a full rebuild on all packet intervals at every snapshot. DSRVM, Flash, and Tulkun agreed on all 204 queried source-destination pairs across six snapshots. Flash and Tulkun ran fresh snapshots. The cumulative update timings below compare the two DSRVM engines and show the median of five measurements per update.

| Devices | Update | Safe sources | Interval-level (µs) | Source-level (µs) |
| ---: | --- | ---: | ---: | ---: |
| 4 | withdrawn | 3 | 15.71 | 18.30 |
| 4 | restored | 3 | 14.74 | 18.23 |
| 8 | withdrawn | 5 | 26.26 | 29.75 |
| 8 | restored | 5 | 25.21 | 29.05 |

On these chains, the source-level overhead is about 3–4 µs per update. The runner still materializes the complete reachability result, including reused observations. The safe set reduces graph recomputation. Its benefit depends on how much work it avoids relative to maintaining and traversing the reverse edges.

## Reproduce

Use the Java artifacts and Tulkun planner environment from the [setup guide](README.md). Pick new output directories when repeating these commands.

```bash
export PYTHONDONTWRITEBYTECODE=1
jdk=/usr/lib/jvm/java-17-openjdk-amd64/bin
python3 -m unittest discover -s exp2 -p test_incremental.py

python3 exp2/track_a/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --planner-python exp2/vendor/tulkun/.venv-local/bin/python \
  --output exp2/output/selective-track-a-repeat

python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --compare-interval --compare-rebuild --output exp2/output/selective-track-b-controlled-repeat

python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --workload exp2/output/track-b-i2-input/workload.json \
  --warmups 3 --repeats 10 --compare-interval --compare-rebuild \
  --output exp2/output/selective-track-b-i2-repeat
```

The summaries contain per-update safe sets, timing samples, and verifier results. [Track A summary](output/selective-track-a/summary.json) · [Controlled Track B summary](output/selective-track-b-controlled/summary.json) · [Internet2 Track B summary](output/selective-track-b-i2/summary.json)
