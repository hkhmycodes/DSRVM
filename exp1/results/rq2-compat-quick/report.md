# Experiment 1 --- Semantic Consistency (RQ1)

**Scope.** Matches are disjunctions of conjunctive cubes (extra-cube probability 0.25); rewrites are per-bit `{const,var,not}` (non-identity probability 0.25); trace predicates come from `{reach, reach_avoid, loop_free, blackhole_free, any}`; local constraints from `{not_next_hop, not_port, forbid_header, preserve_bits}`.  Equal-priority ties are broken by the lower rule id.  The primary check is pointwise equality of the forwarding functions on every state of X.

**Overall: PASS**

## Headline numbers

- N_A (independent fault scenarios, Part A): **16**
- N_B (independent runtime scenarios, Part B): **3**
- N_B,state (states evaluated, initial + post-event): **18**
- N_B,event (effective post-event transitions): **15**
- Part A: 0 verdict disagreements, 0 instances with a forwarding mismatch, 0 witness-replay failures, 0 invariant failures over N_A = 16.
- Part B: 0 verdict disagreements, 0 states with a forwarding mismatch, 0 witness-replay failures, 0 locality failures, 0 invariant failures over N_B,state = 18 (N_B = 3 independent scenarios).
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

Fragment actually exercised (Part A, mutated states): 214 non-table-miss rules, 26% with extra OR-ed match cubes, 31% with a non-identity rewrite.
Source set: on average 77% of the ingress headers are kept in S (headers whose clean trace is a single hop are excluded so that the clean state satisfies the intent).

## Part B --- runtime transitions

- Verdicts over all states: {'VALID': 16, 'INVALID': 2}
- Intent kinds: {'not_next_hop': 1, 'loop_free': 1, 'blackhole_free': 1}
- Event kinds: {'link_down': 5, 'add': 6, 'link_up': 3, 'modify': 1}

## Direct table-miss test

- PASS
