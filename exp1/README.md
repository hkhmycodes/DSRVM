# Experiment 1 --- Semantic Consistency (RQ1)

Primary claim, checked pointwise on every state of X:

    f_DSRVM(z) == f_oracle(z)   on clean states, on mutated states,
                                and after every runtime event.

## Scope (what the generator actually produces)

* Matches: a disjunction of conjunctive cubes (`--dnf-prob`, default 0.25 of
  the rules get 1-2 extra cubes), i.e. general Boolean predicates in DNF.
* Rewrites: per-bit `{const, var, not}` (`--rewrite-prob`, default 0.25 of the
  rules get 1-2 non-identity bits).
* Trace predicates: `{reach, reach_avoid, loop_free, blackhole_free, any}`.
* Local constraints: `{not_next_hop, not_port, forbid_header, preserve_bits}`.
* Equal-priority overlapping rules: the **lower rule id wins** (the model's
  "fixed deterministic tie-breaker"; state this in the paper).
* Source set: all headers at the ingress device, minus headers whose clean trace
  is a single hop (needed so the clean state satisfies the intent); the report
  prints the retained fraction.

`--dnf-prob 0 --rewrite-prob 0` reproduces the old conjunctive/identity fragment.

## Layout

    common.py        types, Boolean polynomials (bitmask evaluation), constraints
    dsrvm.py         DSRVM: effective matches, forwarding, Phi_t (pointwise), checks
    oracle.py        independent procedural hop-by-hop simulator
    generator.py     topologies, rules, intents, fault mutations, runtime events
    checks.py        pointwise f comparison, witness replay, verdict comparison
    invariants.py    disjointness, sum = chi, Phi_t encoding, update locality
    partA.py         fault-directed tests (+ static-topology isolation)
    partB.py         runtime-transition tests
    table_miss.py    deterministic table-miss test
    selftest.py      injects known bugs into DSRVM; the harness must catch them
    report.py        report.md + table_partA.tex (exit status 1 on any failure)
    run_exp1.sh      orchestrator
    supplementary/
        ovs_crosscheck.py        oracle vs Open vSwitch (ofproto/trace)
        start_ovs_userspace.sh   starts OVS with the userspace datapath

## Running

    ./run_exp1.sh --quick                # about a minute
    ./run_exp1.sh --jobs 4               # full run, 5 seeds, 4 in parallel
    ./run_exp1.sh --ovs                  # + OVS cross-check (root, OVS installed)

Full-size numbers per seed on one core: Part A (200 instances) about 2 min,
Part B (50 x 20 events) a few minutes.  Everything is deterministic given
`--seed` and the generator flags.

## What the checks do

Part A (per class: exact quota of accepted instances)
* pointwise f equality, clean and mutated snapshot;
* verdict agreement (validity and violation kind) and witness replay in the
  oracle (local witness: oracle selects the same rule and the constraint is
  violated; trace witness: identical state sequence and the predicate fails);
* invariants on the mutated state: per-device disjointness, sum of effective
  matches = chi_v, Phi_t(z, f(z)) = 1 with exactly one contributing rule, and
  exhaustive Phi_t = chi_R over the valid space when b <= 4;
* static-topology isolation on the SAME instances (link state frozen to the
  clean topology): violations it misses are counted per class;
* every mutation must be effective for the intent's source set; classes with a
  transition-local constraint additionally require the violation to lie on a
  trace from S.

Part B
* the initial state is compared too; a disagreement there is recorded, never
  used to discard the scenario;
* after each event: f equality, verdicts, witness replay, update locality
  (f unchanged outside the safe set U(e)), invariants;
* intents of all seven kinds; modify events change port, priority, rewrite
  or match; N_B,state counts the initial state plus all post-event states.

## Harness self-test

`selftest.py` monkey-patches 11 plausible DSRVM bugs (ignored priority, flipped
tie-break, missing shadowing, first-cube-only matches, `not` read as `var`,
link state ignored, table-miss to a device, loops reported as drops, a
rewritten bit ignored, a Phi_t that ignores the port, a local check that only
inspects the first rule per device) and requires every one to be flagged while
the unmodified DSRVM raises nothing.

## OVS cross-check (supplementary)

Not Mininet: one OVS bridge per device, one patch-port pair per live directed
link, userspace datapath.  Header bit i is bit i of `eth_src`.  The generator
runs in its OVS-representable subset (conjunctive masked matches, constant
set-field rewrites).  For sampled source states the hop sequence, the rule
matched at each hop (via its priority), and loop vs. termination are compared
with the oracle.  OVS's "Final flow" is not used because it only reflects the
last bridge.  Mutating the oracle (flipped tie-break, ignored rewrite bit) makes
the cross-check fail, as it should.
