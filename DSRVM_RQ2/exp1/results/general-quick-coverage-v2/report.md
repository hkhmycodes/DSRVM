# Experiment 1 --- Semantic Consistency (RQ1)

**Scope.** Legacy matches use DNF cubes (extra-cube probability 0.25); legacy rewrites use per-bit `{const,var,not}` (non-identity probability 0.25). General Boolean match/rewrite generation probabilities are 0.4/0.4. The public forwarding path uses device-local compilation and disjoint composition, with a monolithic cross-check. Trace predicates come from `{reach, reach_avoid, loop_free, blackhole_free, any}`; local constraints from `{not_next_hop, not_port, forbid_header, preserve_bits}`.  Equal-priority ties are broken by the lower rule id.  The primary check is pointwise equality of the forwarding functions on every state of X.

**Overall: PASS**

## Headline numbers

- N_A (independent fault scenarios, Part A): **16**
- N_B (independent runtime scenarios, Part B): **3**
- N_B,state (states evaluated, initial + post-event): **18**
- N_B,event (effective post-event transitions): **15**
- Part A: 0 verdict disagreements, 0 instances with a forwarding mismatch, 0 witness-replay failures, 0 invariant failures and 0 device-composition failures over N_A = 16.
- Part B: 0 verdict disagreements, 0 states with a forwarding mismatch, 0 witness-replay failures, 0 locality failures, 0 invariant failures, 0 fresh-composition failures and 0 incremental-composition failures over N_B,state = 18 (N_B = 3 independent scenarios).
- Device fragments compiled across Part B initializations/updates: 38.
- Optional confidence statement (rule of three, 95%): Part A disagreement rate < 0.19 per independent scenario.
- Optional confidence statement (rule of three, 95%): Part B failure rate < 1 per independent scenario (based on N_B, not on the correlated N_B,state).

## Part A --- per fault class

| Fault class | Instances | Oracle-confirmed violations | DSRVM detections | Verdict disagreements | f mismatches (clean/mut) | Static-topology variant missed |
|---|---:|---:|---:|---:|---:|---:|
| blackhole | 2 | 2 | 2 | 0 | 0 | 0 |
| loop | 2 | 2 | 2 | 0 | 0 | 0 |
| wrong_next_hop | 2 | 2 | 2 | 0 | 0 | 0 |
| waypoint | 2 | 2 | 2 | 0 | 0 | 0 |
| priority_shadowing | 2 | 2 | 2 | 0 | 0 | 0 |
| rewrite | 2 | 2 | 2 | 0 | 0 | 0 |
| link_failure | 2 | 2 | 2 | 0 | 0 | 2 |
| clean_control | 2 | 0 | 0 | 0 | 0 | 0 |
| **total** | 16 | 14 | 14 | 0 | | 2 |

Fragment actually exercised (Part A, mutated states): 207 non-table-miss rules, 14% with extra OR-ed match cubes, 57% with a non-identity rewrite, 42% with general Boolean match ASTs, and 120 general rewrite output bits.
Source set: on average 51% of the ingress headers are kept in S (headers whose clean trace is a single hop are excluded so that the clean state satisfies the intent).

## Part B --- runtime transitions

- Verdicts over all states: {'VALID': 18}
- Intent kinds: {'not_port': 1, 'not_next_hop': 2}
- Event kinds: {'remove': 5, 'modify': 2, 'add': 4, 'link_down': 2, 'link_up': 2}

### Dynamic rule-change coverage
- Instrumented Part B result files: 1/1.
- Added rule versions: 4 (2 with general match ASTs; 4 with general rewrites; 6 general rewrite output bits).
- Modified rule versions after the event: 2 (1 with general match ASTs; 1 with general rewrites; 1 general rewrite output bits).
- Across added + modified rule versions: 3 general-match AST rules (50.0%); 5 rules with general rewrite AST bits (83.3%); 7/34 output bits are generalized (20.6%).
- Of 2 modified rule versions, match fields changed 1 times (0 changes resulted in a general match AST); rewrite fields changed 0 times (0 changes resulted in general rewrite bits).
- Removed rule versions: 5 (2 had general match ASTs; 1 general rewrite output bits removed).
- Coverage accounting: PASS (0 inconsistencies).

## Direct table-miss test

- PASS

## General Boolean and device-decomposition self-test

- passed: True
- checks: {'general_match_and_rewrite_ast': True, 'independent_oracle_and_monolithic_equivalence': True, 'exhaustive_transition_encoding': True, 'generalized_rewrite_coverage_classifier': True, 'initial_device_composition': True, 'dynamic_link_down_up': True, 'dynamic_general_rule_modify': True, 'dynamic_rule_add_remove': True}
