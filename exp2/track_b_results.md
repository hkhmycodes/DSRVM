# Experiment 2 Track B results

DSRVM, Flash, and APKeep agreed at every checked update boundary in both workloads. The controlled workload exercised positive loop detection, persistence through an unrelated update, and removal. The Internet2 projection exercised updates on public forwarding data and stayed loop-free.

## Controlled update stream

The network has four devices. Initially, traffic to `10.0.0.1` stops at C. The first update installs C → A, closing A → B → C → A. The second update forwards a different /32 from B to D. The last update removes C → A for the original address. D also forwards the original address toward A, so traffic from D can enter the cycle while it exists. We compared the set of looping IPv4 prefixes across the network.

| Snapshot | Event | Looping prefix reported by all three tools |
| --- | --- | --- |
| Initial | Load the initial forwarding table | None |
| 1 | Add C → A for `10.0.0.1/32` | `10.0.0.1/32` |
| 2 | Add B → D for `10.0.0.2/32` | `10.0.0.1/32` |
| 3 | Remove C → A for `10.0.0.1/32` | None |

Each tool ran five warmups and 20 measured replays. Every replay kept the model alive across the three updates.

## Public Internet2 projection

Used the nine-device Internet2 topology, initial FIB, and first eight lines of the incremental trace distributed with Tulkun. The input FIB contained 70,413 device-prefix entries after grouping equal prefixes by device. The projector selected one address per trace prefix, evaluated longest-prefix forwarding at each device, and wrote the resulting action as a /32. It stripped logical interface suffixes to resolve physical next hops and mapped exits with no modeled next hop to drop. The projected initial snapshot had 72 rules. One native trace line made no change to the selected addresses. The other seven yielded one projected update apiece.

Each tool ran three warmups and ten measured replays. All eight snapshots were loop-free, including the initial snapshot. A separate deterministic walk over the projected forwarding graphs reproduced the expected verdicts for both workloads. The Internet2 result applies to the eight chosen addresses and seven projected updates. [Tulkun public artifact](https://github.com/sngroup-xmu/ddpv-public/tree/main/config/i2)

## Update-to-verdict latency

Times are milliseconds. Samples pool the measured updates within each workload for each tool. The timer starts when each in-memory update is delivered and stops when the adapter has formed its current loop verdict. Input file reads, initial model creation, process startup, and result printing were outside this timer. Java adapters decode the in-memory rule fields inside the timer. DSRVM receives pre-parsed update objects. Runs used OpenJDK 17.0.21.1 for Flash and APKeep and Python 3.14.4 for DSRVM on the same host.

| Workload | Tool | Samples | Median (ms) | p95 (ms) | p99 (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| Controlled | DSRVM | 60 | 0.394 | 0.444 | 0.456 |
| Controlled | Flash | 60 | 0.131 | 0.198 | 0.321 |
| Controlled | APKeep | 60 | 0.328 | 0.663 | 0.828 |
| Internet2 projection | DSRVM | 70 | 321.304 | 351.566 | 413.258 |
| Internet2 projection | Flash | 70 | 0.142 | 0.206 | 0.302 |
| Internet2 projection | APKeep | 70 | 0.214 | 0.340 | 0.370 |

DSRVM rebuilt its forwarding relation on every update. Flash updated its inverse model incrementally, then the adapter checked for cycles across the resulting packet classes. APKeep updated its predicate model and ran its native incremental check, then its public checker searched the current model across all devices so a loop persisting through an unrelated update was still visible. For a projected rule replacement, both Java adapters applied the withdrawal and insertion before checking the endpoint state. These timings describe the tested prototype paths and workload sizes.

## Reproduce

Run from the workspace root with the Flash and APKeep JARs built. Use new output directory names when repeating a run.

```bash
export PYTHONDONTWRITEBYTECODE=1
jdk=/usr/lib/jvm/java-17-openjdk-amd64/bin
python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --output exp2/output/track-b-controlled-repeat

mkdir -p exp2/output/track-b-i2-input-repeat
python3 exp2/track_b/project_i2.py exp2/vendor/tulkun/config/i2 \
  --metadata exp2/output/track-b-i2-input-repeat/projection.json \
  > exp2/output/track-b-i2-input-repeat/workload.json
python3 exp2/track_b/run.py --java "$jdk/java" --javac "$jdk/javac" \
  --workload exp2/output/track-b-i2-input-repeat/workload.json \
  --output exp2/output/track-b-i2-repeat --warmups 3 --repeats 10
```

The [controlled samples](output/track-b-controlled/summary.json), [Internet2 samples](output/track-b-i2/summary.json), and [projection provenance](output/track-b-i2-input/projection.json) contain the raw per-update results and source event mapping. Both run directories also contain the Java logs and replay inputs.
