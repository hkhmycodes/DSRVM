# Experiment 1 --- Semantic Consistency (RQ1)

**Scope.** Matches are disjunctions of conjunctive cubes (extra-cube probability 0.25); rewrites are per-bit `{const,var,not}` (non-identity probability 0.25); trace predicates come from `{reach, reach_avoid, loop_free, blackhole_free, any}`; local constraints from `{not_next_hop, not_port, forbid_header, preserve_bits}`.  Equal-priority ties are broken by the lower rule id.  The primary check is pointwise equality of the forwarding functions on every state of X.

**Overall: PASS**

## Headline numbers

- N_A (independent fault scenarios, Part A): **1000**
- N_B (independent runtime scenarios, Part B): **250**
- N_B,state (states evaluated, initial + post-event): **5250**
- N_B,event (effective post-event transitions): **5000**
- Part A: 0 verdict disagreements, 0 instances with a forwarding mismatch, 0 witness-replay failures, 0 invariant failures over N_A = 1000.
- Part B: 0 verdict disagreements, 0 states with a forwarding mismatch, 0 witness-replay failures, 0 locality failures, 0 invariant failures over N_B,state = 5250 (N_B = 250 independent scenarios).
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

Fragment actually exercised (Part A, mutated states): 13691 non-table-miss rules, 25% with extra OR-ed match cubes, 25% with a non-identity rewrite.
Source set: on average 66% of the ingress headers are kept in S (headers whose clean trace is a single hop are excluded so that the clean state satisfies the intent).

## Part B --- runtime transitions

- Verdicts over all states: {'VALID': 3658, 'INVALID': 1592}
- Intent kinds: {'not_next_hop': 68, 'not_port': 68, 'reach': 34, 'reach_avoid': 26, 'loop_free': 23, 'blackhole_free': 31}
- Event kinds: {'link_down': 1087, 'add': 1128, 'link_up': 632, 'remove': 1042, 'modify': 1111}

## Direct table-miss test

- PASS

## Harness self-test (injected DSRVM bugs)

- detected 11/11 injected bugs
