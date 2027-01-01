# Experiment 1 --- Semantic Consistency and Model Conformance (RQ1)

Primary semantic claim, checked pointwise over every finite state:

    f_DSRVM(z) == f_oracle(z)

The public DSRVM forwarding path compiles device-local forwarding fragments and composes their disjoint source-state domains. The former monolithic global compiler remains available as an equivalence baseline. The procedural oracle independently evaluates Boolean expression trees and performs hop-by-hop forwarding.

## Semantic scope

Two backward-compatible generation profiles are available.

* Legacy profile: matches as DNF over conjunctive cubes and per-output-bit `{const,var,not}` rewrites. This reproduces the archived RQ1 experiment.
* Generalized profile: general Boolean match predicates and header rewrites represented as finite ASTs over header bits. Supported operations are `const`, `bit`, `not`, n-ary `and`, `or`, `xor`, and `ite`. A general match AST supersedes the DNF fields. Each rewrite output bit is an independent Boolean AST.

The generalized generation probabilities default to zero, preserving the exact legacy experiment configuration. Enable the extended profile explicitly:

    ./run_exp1.sh --quick --general-match-prob 0.6 --general-rewrite-prob 0.6 --out results/general-quick
    ./run_exp1.sh --general-match-prob 0.6 --general-rewrite-prob 0.6 --out results/generalized

The DSRVM polynomial compiler and procedural oracle do not share an evaluator. The deterministic `generalized_selftest.py` includes hand-authored nested expressions so generalized behavior is exercised even when the randomized legacy profile is selected.

## Device-wise architecture

* `compile_device_fragment`: compiles a device's local rules and local transition rows.
* `compose_device_fragments`: composes local forwarding maps, rejecting overlapping or incomplete state domains.
* `device_relation_fragments` / `compose_device_relations`: expose composition at transition-relation level.
* `DeviceVerifier`: retains device fragments and recompiles only the source device affected by rule add/remove/modify or directed-link up/down.

This demonstrates device-wise software decomposition within one Python process. It does not claim multi-process execution or a distributed control plane.

## Part A

* Pointwise forwarding equality on clean and fault-mutated snapshots.
* Verdict agreement, violation-kind agreement and independent witness replay.
* DSRVM invariants: effective-match disjointness, sum-to-device-indicator and transition encoding.
* Monolithic versus device-local forwarding and relation composition.
* Static-topology isolation on the same fault instances.
* Coverage counters distinguish DNF cubes, general match ASTs, legacy rewrites and general rewrite bits.

## Part B

* Initial state comparison; no scenario is discarded based on DSRVM agreement.
* After each effective event: forwarding equality, verdict agreement, witness replay, update locality and model invariants.
* Dynamic link down/up and rule add/remove/modify; modified rules may change general predicates and rewrite ASTs.
* Persistent device fragments rebuild only the affected source-device fragment and are compared with fresh compilation and the independent oracle after every event.
* Dynamic coverage counters inspect the actual rule version introduced by each add or modify event (and the removed version for remove events). They count general match ASTs, rules containing at least one generalized rewrite output bit, total generalized rewrite output bits, and total rewrite output bits.
* For modify events, separate counters record whether the match or rewrite field itself changed and whether the resulting field uses generalized AST syntax. This avoids treating a port-only or priority-only update as evidence that a Boolean expression was dynamically modified.
* The report checks that add/modify/remove coverage counts agree with the event histogram and that generalized feature counts do not exceed their denominators.

## Running

    ./run_exp1.sh --quick
    ./run_exp1.sh --quick --general-match-prob 0.6 --general-rewrite-prob 0.6 --out results/general-quick
    ./run_exp1.sh --general-match-prob 0.6 --general-rewrite-prob 0.6 --out results/generalized
    ./run_exp1.sh --jobs 4 --ovs

Use different `--out` directories for legacy and generalized runs. Full-size Part A defaults to 25 instances per fault class per seed; Part B defaults to 50 scenarios per seed and 20 effective events per scenario.

## Independent self-tests

`selftest.py` injects known DSRVM bugs. `generalized_selftest.py` exercises nested predicates, nested/cross-bit rewrites, exhaustive small-state transition encoding, monolithic/device-composed/oracle equivalence, dynamic link down/up, and rule modify/add/remove.

## OVS cross-check

The supplementary OVS check remains restricted to conjunctive masked matches and constant set-field rewrites. It is not evidence for arbitrary Boolean AST support. It uses a userspace OVS datapath and is not a Mininet experiment.

## Post-process the uploaded full generalized experiment

The completed five-seed generalized RQ1 run is archived in `results/full-generalized-v1`. To regenerate its report, LaTeX tables, aggregate JSON, per-seed CSV, checksums, and SVG diagrams without rerunning the experiment, use:

```bash
python3 process_full_generalized.py
python3 plot_full_generalized.py
```

Or run both stages with:

```bash
bash postprocess_full_generalized.sh
```

See [POSTPROCESSING_FULL_GENERALIZED.md](POSTPROCESSING_FULL_GENERALIZED.md) for input validation, output inventory, and interpretation notes. These scripts are specific to the `full-generalized-v1` profile and do not mix in the earlier legacy-profile results or the separate legacy OVS cross-check.
