# Experiment 2 Track A results

Flash and Tulkun agreed with DSRVM on **204 distinct reachability queries across six snapshots**. A route withdrawal made three pairs unreachable in the four-device topology and five in the eight-device topology. Restoring the route restored all pairs.

## Workload

Both tools received the same two synthetic bidirectional chain topologies, with four and eight devices. Every device owns one IPv4 /32 destination. Each snapshot uses single-next-hop forwarding, with all other traffic dropped. Each query asks whether a source can reach a distinct destination using that destination’s address. The six snapshots cover the initial rules, a single middle-device route withdrawal, and the restored rules for each topology.

Tulkun’s stock all-pairs planner uses a shortest-path-plus-two-hop bound. The Flash adapter applies the same bound to flows selected by Flash’s inverse model. On these chains the tested paths follow the unique route to the destination or stop at a drop, so the bound does not change any verdict. The DSRVM reference was also checked against the expected chain outcomes.

## Measurements

Each tool ran one warmup and five measured repetitions per snapshot on an AMD Ryzen 7 5800H with OpenJDK 17.0.21.1. Both processes had the same 16 logical CPUs available. The Flash adapter’s query loop is single-threaded. Tulkun used its default simulator configuration.

| Devices | Snapshot | Reachable pairs | Flash build (ms) | Flash verify (ms) | Tulkun init (ms) | Tulkun verify (ms) | Flash peak RSS (MiB) | Tulkun peak RSS (MiB) |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | initial | 12/12 | 6.544 | 0.227 | 0.598 | 3.374 | 94.9 | 97.4 |
| 4 | withdrawn | 9/12 | 6.939 | 0.235 | 0.960 | 3.109 | 94.3 | 94.4 |
| 4 | restored | 12/12 | 9.520 | 0.253 | 0.618 | 1.910 | 96.6 | 89.9 |
| 8 | initial | 56/56 | 7.955 | 0.400 | 0.636 | 8.050 | 107.6 | 148.8 |
| 8 | withdrawn | 51/56 | 7.547 | 0.407 | 0.596 | 6.279 | 111.1 | 141.1 |
| 8 | restored | 56/56 | 7.656 | 0.382 | 0.613 | 9.674 | 107.2 | 153.4 |

Timing columns show medians. Flash build measures topology construction and insertion of the full forwarding table after input parsing. Flash verify measures the adapter’s queries over the resulting inverse model. Tulkun init and verify are the simulator’s native timers. DPVNet generation also took **314.8 ms** for four devices and **315.6 ms** for eight, measured once per topology as planner process wall time, including Python startup. Each peak RSS value covers one JVM process across its warmup and measured trials. Tulkun planner memory was outside that process.

The verdict comparison covers identical inputs. The timing columns reflect each implementation’s own measurement boundaries and do not support a speedup claim. Each changed state was loaded as a fresh snapshot, so this run provides snapshot results. Public trace workloads, incremental update-to-verdict latency, and broader scaling measurements are still pending.

## Reproduce

Run from the workspace root after building both Java artifacts and setting up the Tulkun planner. Choose a new output directory for each run.

```bash
PYTHONDONTWRITEBYTECODE=1 python3 exp2/track_a/run.py \
  --java /usr/lib/jvm/java-17-openjdk-amd64/bin/java \
  --javac /usr/lib/jvm/java-17-openjdk-amd64/bin/javac \
  --planner-python exp2/vendor/tulkun/.venv-local/bin/python \
  --output exp2/output/track-a-repeat --repeats 5
```

Flash revision `b22993080047`. Tulkun revision `e6be5ef0c10c`.

The [machine-readable results](output/track-a-results/summary.json) include every measured timing sample. The [four-device logs](output/track-a-results/chain-4/) and [eight-device logs](output/track-a-results/chain-8/) contain both tools’ outputs, the shared inputs, and the checked verdict tables.
