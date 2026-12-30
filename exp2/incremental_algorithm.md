# DSRVM incremental verification algorithm

The Experiment 2 implementation handles destination-based IPv4 forwarding with one output per rule, unchanged headers, and fixed links. It maintains the current rule tables, the partition of IPv4 into intervals, and cached reachability and loop verdicts. It accepts rule additions, withdrawals, and replacements in order.

## Determine the safe set

Compute a separate safe set for each affected packet interval.

1. **Find the candidate intervals.** Use the old and new prefixes of the edited rule. Split at any new boundary and keep the old boundaries until the update is processed. Every address within an interval matches the same rules in both snapshots.
2. **Find the changed next hops.** Recalculate the winning rule at the edited devices within those intervals. The longest prefix wins, with the lowest rule ID breaking ties. A table miss forwards to the drop sink. Compare the old and new next hop and put each changed device in the seed set $C_I$. A shadowed edit yields no changed decision. If two output ports lead to the same next hop, the port is updated in the forwarding relation and both graph verdicts remain valid.
3. **Walk backward from the seeds.** Start a worklist with $C_I$. For every device removed from the worklist, add its unseen predecessors from both the old and new graphs. Stop when the worklist is empty. The visited devices are the sources to reverify for interval $I$. If the seed set is empty, the safe set is empty.

Formally, $S_I$ consists of the sources that can reach $C_I$ in the union of the old and new edge sets. A path of length zero counts, so the changed devices belong to $S_I$. The visited set also prevents the backward search from repeating forever around a loop.

**Why it is safe.** If the old and new trajectories from a source ever differ, their first differing step must leave a device whose next hop changed. The shared prefix of the two trajectories leads to that device, so the backward search includes the source. Every source outside $S_I$ therefore has the same trajectory and can keep its verdict. A source inside $S_I$ needs rechecking because its trajectory may change, even when its final verdict stays the same.

## Worked example

For `10.0.0.1/32`, the initial forwarding is `D → A → B → C → drop`. Installing `C → A` changes the next hop only at C. The backward search starts at C and finds B, A, and D, so the safe set is **{A, B, C, D}**. All four sources now enter the loop, including D outside the cycle.

The next event installs `B → D` for `10.0.0.2/32`. B is the only seed and has no predecessor for that packet class, so the safe set is **{B}** for `10.0.0.2/32`. The cached loop verdict for `10.0.0.1/32` still applies. Withdrawing `C → A` then rechecks the original four sources and clears their loop verdicts. [Controlled workload](track_b/workload.json) · [Recorded safe sets](output/selective-track-b-controlled/summary.json)

## Incremental algorithm

```text
Initialize:
    Partition IPv4 at all installed prefix boundaries.
    For each interval, resolve forwarding at every device.
    Build reverse edges and compute the initial verdicts.

For each rule event:
    Split at any new prefix boundary.
    Apply the complete rule edit to the current tables.
    Recalculate the forwarding actions on the edited devices and ranges.

    For each interval with a changed action:
        Update its forwarding actions and reverse edges.
        Find the devices whose next hop changed.
        Find the safe sources by walking backward in both graphs.
        Recompute verdicts for safe sources using the new graph.
        Reuse verdicts for sources outside the safe set.

    Remove boundaries no longer used by any installed rule.
    Publish the verdict for the current snapshot.
```

**Reachability.** For each safe source, follow the new next hops until reaching the drop sink, revisiting a device, or leaving the safe set. On leaving the safe set, reuse the cached reachable destinations of the device just reached. Its trajectory cannot return to the safe set because the set includes every predecessor that can enter it.

**Loop verification.** Keep the cached loop status outside the safe set. A changed device whose new next hop exits the safe set toward a loop-free device or the drop sink gives a known loop-free outcome. Propagate that outcome backward through the new graph. The remaining safe sources reach a cycle or reach a cached looping source. The reported loop status includes sources that feed into a cycle.

With reverse edges available, the safe-set search visits only the selected vertices and their incoming edges in the two graphs. Interval maintenance, per-source verification, and producing the complete verdict also contribute to update latency.

## Inspect and verify

To list each changed address range, its edited devices, and its safe sources, run this from the workspace root.

```bash
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=exp2 python3 - <<'PY'
import json
from pathlib import Path
from benchmark import audit_updates, prepare

workload = json.loads(Path("exp2/track_b/workload.json").read_text())
print(json.dumps(audit_updates(prepare(workload)), indent=2))
PY
```

The benchmark defaults to source-level verification. Use `--engine interval` to recheck whole changed intervals or `--engine rebuild` to evaluate each snapshot from scratch. [Implementation](incremental.py) · [Regression tests](test_incremental.py) · [Benchmark results](selective_results.md)
