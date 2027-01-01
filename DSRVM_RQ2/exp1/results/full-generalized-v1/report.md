# Experiment 1 --- Semantic Consistency (RQ1)

**Scope.** Legacy matches use DNF cubes (extra-cube probability 0.25); legacy rewrites use per-bit `{const,var,not}` (non-identity probability 0.25). General Boolean match/rewrite generation probabilities are 0.4/0.4. The public forwarding path uses device-local compilation and disjoint composition, with a monolithic cross-check. Trace predicates come from `{reach, reach_avoid, loop_free, blackhole_free, any}`; local constraints from `{not_next_hop, not_port, forbid_header, preserve_bits}`.  Equal-priority ties are broken by the lower rule id.  The primary check is pointwise equality of the forwarding functions on every state of X.

**Overall: PASS**

## Headline numbers

- N_A (independent fault scenarios, Part A): **1000**
- N_B (independent runtime scenarios, Part B): **250**
- N_B,state (states evaluated, initial + post-event): **5250**
- N_B,event (effective post-event transitions): **5000**
- Part A: 0 verdict disagreements, 0 instances with a forwarding mismatch, 0 witness-replay failures, 0 invariant failures and 0 device-composition failures over N_A = 1000.
- Part B: 0 verdict disagreements, 0 states with a forwarding mismatch, 0 witness-replay failures, 0 locality failures, 0 invariant failures, 0 fresh-composition failures and 0 incremental-composition failures over N_B,state = 5250 (N_B = 250 independent scenarios).
- Device fragments compiled across Part B initializations/updates: 6898.
- Optional confidence statement (rule of three, 95%): Part A disagreement rate < 0.003 per independent scenario.
- Optional confidence statement (rule of three, 95%): Part B failure rate < 0.012 per independent scenario (based on N_B, not on the correlated N_B,state).

## Part A --- per fault class

| Fault class | Instances | Oracle-confirmed violations | DSRVM detections | Verdict disagreements | f mismatches (clean/mut) | Static-topology variant missed |
|---|---:|---:|---:|---:|---:|---:|
| blackhole | 125 | 125 | 125 | 0 | 0 | 0 |
| loop | 125 | 125 | 125 | 0 | 0 | 0 |
| wrong_next_hop | 125 | 125 | 125 | 0 | 0 | 0 |
| waypoint | 125 | 125 | 125 | 0 | 0 | 0 |
| priority_shadowing | 125 | 125 | 125 | 0 | 0 | 0 |
| rewrite | 125 | 125 | 125 | 0 | 0 | 0 |
| link_failure | 125 | 125 | 125 | 0 | 0 | 125 |
| clean_control | 125 | 0 | 0 | 0 | 0 | 0 |
| **total** | 1000 | 875 | 875 | 0 | | 125 |

Fragment actually exercised (Part A, mutated states): 13637 non-table-miss rules, 14% with extra OR-ed match cubes, 55% with a non-identity rewrite, 39% with general Boolean match ASTs, and 8178 general rewrite output bits.
Source set: on average 64% of the ingress headers are kept in S (headers whose clean trace is a single hop are excluded so that the clean state satisfies the intent).

## Part B --- runtime transitions

- Verdicts over all states: {'VALID': 3622, 'INVALID': 1628}
- Intent kinds: {'not_port': 51, 'not_next_hop': 56, 'reach_avoid': 32, 'blackhole_free': 32, 'loop_free': 35, 'reach': 44}
- Event kinds: {'remove': 1114, 'modify': 1128, 'add': 1066, 'link_down': 1071, 'link_up': 621}

### Dynamic rule-change coverage
- Instrumented Part B result files: 5/5.
- Added rule versions: 1066 (433 with general match ASTs; 421 with general rewrites; 629 general rewrite output bits).
- Modified rule versions after the event: 1128 (455 with general match ASTs; 449 with general rewrites; 698 general rewrite output bits).
- Across added + modified rule versions: 888 general-match AST rules (40.5%); 870 rules with general rewrite AST bits (39.7%); 1327/13154 output bits are generalized (10.1%).
- Of 1128 modified rule versions, match fields changed 276 times (97 changes resulted in a general match AST); rewrite fields changed 303 times (126 changes resulted in general rewrite bits).
- Removed rule versions: 1114 (433 had general match ASTs; 639 general rewrite output bits removed).
- Coverage accounting: PASS (0 inconsistencies).

## Direct table-miss test

- PASS

## Harness self-test (injected DSRVM bugs)

- detected 11/11 injected bugs

## General Boolean and device-decomposition self-test

- passed: True
- checks: {'general_match_and_rewrite_ast': True, 'independent_oracle_and_monolithic_equivalence': True, 'exhaustive_transition_encoding': True, 'generalized_rewrite_coverage_classifier': True, 'initial_device_composition': True, 'dynamic_link_down_up': True, 'dynamic_general_rule_modify': True, 'dynamic_rule_add_remove': True}

## Reproducibility and profile note

- Exact source/results commit: 476493da75f5867564ef789cbc957eb52be64298
- Source tree: https://github.com/hkhmycodes/DSRVM/tree/476493da75f5867564ef789cbc957eb52be64298/DSRVM_RQ2/exp1
- This is the full-generalized-v1 profile; do not pool it with the legacy-profile RQ1 run.
- No OVS cross-check was run in this generalized-v1 experiment folder.
- INVALID in Part B is an intent-violation verdict, not an implementation failure.
- Part B uncertainty bounds use 250 independent scenarios, not 5,250 correlated states.
- Device-wise decomposition is in-process; this experiment is not a distributed-control-plane deployment.

See aggregate_results.json for seed-level summaries, input hashes, parameters, and provenance.
