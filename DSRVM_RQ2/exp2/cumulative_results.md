# Cumulative verification results

## Forwarding model and update semantics

The Experiment 2 engine evaluates the DSRVM transition relation directly for destination-only IPv4 forwarding. For every installed prefix, its first address and the address immediately after its last address define partition boundaries. Every rule has a constant match value on each resulting interval. For address interval (I) at device (v), the action is that of the longest matching prefix, with the lowest rule ID breaking ties. A table miss takes the drop action. This selects the same unique effective rule as the symbolic rebuild and preserves both the output port and next hop.

The engine starts from the initial rules and consumes events in order. It splits an interval when an incoming rule introduces a boundary. It recomputes only the old and new rule ranges on the devices named by the event. A replacement applies both rule changes before publishing a verdict. Boundaries disappear once the last rule using them is withdrawn. Intervals whose forwarding actions did not change keep their cached graph observations. Within a changed interval, loop checking follows the functional graph and classifies each device once. Cached results include destinations reached and whether a source can enter a loop, including sources outside the cycle. The engine reads no later event to build its current partition.

The original symbolic rebuild remains available through `--engine rebuild`. The online engine covers one output per rule, unchanged headers, and fixed links in the Experiment 2 harness. Experiment 1 still exercises the general symbolic model, including rewrites and link changes.

## Correctness checks

- The equivalence tests checked the complete forwarding action and both verdict types against the symbolic rebuild. They exercised overlapping prefixes, equal-prefix ties, table misses, replacement across devices, boundary removal, and ten randomized update sequences.
- Experiment 1 quick mode passed its semantic, locality, and table-miss checks.
- Track A verified 204 distinct reachability queries across six snapshots. Track B outcomes are shown with the measurements below.

## Track B loop verification

All four verifier runs agreed with the independent graph walk at every boundary. The controlled stream created, preserved, and removed the same loop. The nine-device Internet2 projection stayed loop-free across seven updates on eight selected destination addresses. The controlled workload used five warmups and 20 measured replays per engine. Internet2 used three warmups and ten measured replays.

| Workload | Tool | Samples | Median (ms) | p95 (ms) | p99 (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Controlled | DSRVM | 60 | 0.044 | 0.073 | 0.095 |
| Controlled | DSRVM rebuild | 60 | 0.530 | 0.633 | 0.731 |
| Controlled | Flash | 60 | 0.152 | 0.207 | 0.288 |
| Controlled | APKeep | 60 | 0.421 | 0.689 | 0.740 |
| Internet2 projection | DSRVM | 70 | 0.025 | 0.046 | 0.060 |
| Internet2 projection | DSRVM rebuild | 70 | 425.060 | 430.636 | 441.107 |
| Internet2 projection | Flash | 70 | 0.182 | 0.257 | 0.317 |
| Internet2 projection | APKeep | 70 | 0.316 | 0.404 | 0.609 |

DSRVM’s median latency improved by **12.1×** on the controlled stream and **17,158×** on the Internet2 projection versus its own rebuild. All runs used the same workloads and host. Timers include construction of the loop-prefix verdict. The Java baseline adapters and their measurement boundaries are described in the [original Track B report](track_b_results.md). The Internet2 numbers apply to the selected addresses and updates.

## Track A all-pairs reachability

DSRVM kept its model across the withdrawal and restoration and also independently loaded each snapshot fresh. Flash and Tulkun verified fresh snapshots. All three agreed on the 204 queried source-destination pairs. Each snapshot timing is the median of five measurements after one warmup.

| Devices | Snapshot | Reachable pairs | DSRVM build / verify (ms) | Flash build / verify (ms) | Tulkun init / verify (ms) | DSRVM cumulative update (ms) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 4 | initial | 12/12 | 0.037 / 0.016 | 9.036 / 0.258 | 0.600 / 2.316 | — |
| 4 | withdrawn | 9/12 | 0.036 / 0.016 | 8.736 / 0.278 | 0.780 / 11.997 | 0.018 |
| 4 | restored | 12/12 | 0.036 / 0.015 | 7.794 / 0.259 | 0.705 / 2.197 | 0.019 |
| 8 | initial | 56/56 | 0.137 / 0.072 | 10.389 / 0.495 | 0.545 / 7.228 | — |
| 8 | withdrawn | 51/56 | 0.112 / 0.054 | 10.438 / 0.534 | 0.615 / 7.222 | 0.039 |
| 8 | restored | 56/56 | 0.116 / 0.057 | 10.133 / 0.583 | 0.631 / 6.436 | 0.042 |

Tulkun’s one-time planner wall times were 666.7 ms and 416.4 ms for the four- and eight-device topologies. Tulkun uses its native simulator timings. The DSRVM timer covers full interval verdicts, including the packet classes outside the queried destination addresses. The matched reachability comparison checks the queried pairs. Track A timing boundaries differ by tool.

## Reproduce

Use the built Java artifacts and the Tulkun planner environment from the [setup guide](README.md). Pick new output directories when repeating these commands.

```bash
export PYTHONDONTWRITEBYTECODE=1
jdk=/usr/lib/jvm/java-17-openjdk-amd64/bin
python3 -m unittest discover -s exp2 -p test_incremental.py

python3 exp2/track_a/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --planner-python exp2/vendor/tulkun/.venv-local/bin/python \
  --output exp2/output/cumulative-track-a-repeat

python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --compare-rebuild --output exp2/output/cumulative-track-b-controlled-repeat

python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --workload exp2/output/track-b-i2-input/workload.json \
  --warmups 3 --repeats 10 --compare-rebuild \
  --output exp2/output/cumulative-track-b-i2-repeat
```

Raw timing samples and verdict counts are in the [Track A summary](output/cumulative-track-a/summary.json), [controlled Track B summary](output/cumulative-track-b-controlled/summary.json), and [Internet2 Track B summary](output/cumulative-track-b-i2/summary.json). The [Internet2 projection metadata](output/track-b-i2-input/projection.json) records the source trace mapping.
