# Interpretation of the original APKeep smoke run

**Status: diagnostic only; do not use this run for a cross-verifier correctness or performance claim.**

This run was generated before the ingress-safe loop-update ordering was added to `fat_tree.py`. It is retained unchanged so the original workload and raw outputs remain reproducible.

## What the run established

- The pinned APKeep commit accepted the generated topology, initial forwarding table, and all 42 primitive update files.
- The APKeep process completed without a runtime error.
- APKeep reported the intended four-switch loop at primitive event 21 (`loop-insert-00021-install`).

## Why its loop trace was not fully aligned

The original insertion order created two transient same-link U-turns at primitive events 17 and 19. DSRVM's trace state is `(packet class, device)` and does not include the ingress port, so it classified those states as loops. APKeep's checker excludes forwarding out of the same port on which the packet arrived; see the ingress-port exclusion in the pinned upstream `Checker.java` traversal.

Consequently, the original run showed DSRVM loop states at events 17 and 19 that APKeep did not report. This is a model-semantics mismatch in the workload's intermediate states, not evidence that either verifier missed the intended four-switch cycle. APKeep's API also reports affected-update witnesses rather than a persistent full-network snapshot verdict, so its witness at event 21 should not be expected to repeat on every later event while the loop remains present.

## Corrective workload revision

The generator now orders loop insertion as follows: redirect `edge-0-1` to `agg-0-1`, redirect `agg-0-0` to `edge-0-1`, then add `edge-0-0` to `agg-0-0`. This closes the intended four-switch cycle without the earlier same-link transient U-turns. Removal first withdraws the final rule, then restores the original next hops.

Rerun the smoke test using a new output directory so this diagnostic run is not overwritten. Validate that both DSRVM engines remain loop-free before the final insertion and report the intended loop after it, while APKeep reports a witness on that final insertion.

## Measurement caveats

- This was one measured repetition with zero warmups; it is a smoke test, not a performance sample.
- APKeep's `Check property time` is printed as whole milliseconds and appeared as `0ms`; that is a timer-resolution result, not proof that property checking took zero time.
- The 2,362.3 MiB process-tree RSS is a 10 ms sampled OS-level estimate for this run. It differs from APKeep's own reported memory field and needs repeated measurements before interpretation.
- Do not rank APKeep against DSRVM from these timings. First rerun with the corrected workload ordering and collect warmups and repeated fresh-process measurements.

Relevant source locations:

- Pinned APKeep checker: https://github.com/XJTU-NetVerify/apkeep/blob/7b71bff46f247ca623d39ccab65c03c0ec01cb6b/src/main/java/apkeep/checker/Checker.java
- DSRVM trace implementation: https://github.com/hkhmycodes/DSRVM/blob/exp/rq2-external-comparison/DSRVM_RQ2/exp1/dsrvm.py
- Corrected workload generator: https://github.com/hkhmycodes/DSRVM/blob/exp/rq2-external-comparison/DSRVM_RQ2/exp2/fat_tree.py
