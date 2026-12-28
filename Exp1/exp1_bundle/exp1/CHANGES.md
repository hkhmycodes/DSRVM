# Changes relative to the original bundle

## Bugs / methodology gaps fixed
1. **Part A never finished.** `invariants.check_encoding` expanded Phi_t into an
   explicit polynomial (2^(b+m+q) monomials per rule). Phi_t is now evaluated
   pointwise (algebraically the same expression); the expanded form is kept in
   `dsrvm.phi_encoding` only for cross-validation at tiny b.
2. **Tie-break mismatch.** Equal-priority overlapping rules were resolved with
   the lower rid in DSRVM but the higher rid in the oracle, so the two
   implementations disagreed on clean states. Oracle aligned; documented.
3. **Part B silently discarded** scenarios whose initial DSRVM/oracle
   forwarding disagreed (rejection on the quantity under test). Now recorded.
4. **Mutation and intent used different source sets** in Part A (intent drew its
   own random ingress), so most mutations were irrelevant to the intent and
   acceptance was very low. The intent is now built on the same source set and
   mutations are drawn from `intent.S`.
5. **Loop and rewrite classes could not be generated** (0 accepted in the
   original). Loop: close a cycle on a clean trace (exact-match rule that
   rewrites the header back to an earlier hop's state). Rewrite: with S = all
   headers and identity rewrites every header is already a legal successor, so
   a forbidden-header cube cannot exist; replaced by a `preserve_bits`
   constraint on bits the clean network never rewrites.
6. Waypoint / wrong-next-hop mutations now search for an on-path device that
   has a link to the target; link-failure no longer picks already-dead links.
7. Effectiveness gate for local-constraint classes: the violation must lie on a
   trace from S (as stated in the methodology), not anywhere in X.

## Coverage added
* Rewrites other than identity in clean networks and in runtime events.
* General Boolean matches (OR of cubes).
* Intent kinds in Part B (was `reach` only); modify events change port,
  priority, rewrite or match (was port only).
* Locality and invariants now run for every b (was b <= 6 / skipped at b = 8).
* Witness replay in Part B (was Part A only).
* Static-topology isolation runs inside Part A on the same instances.

## New
* `selftest.py` (bug injection), real `supplementary/ovs_crosscheck.py`
  (was a stub that computed nothing), `report.py` writes `table_partA.tex`
  and the N_A / N_B / N_B,state / N_B,event headline, `run_exp1.sh --jobs/--ovs`,
  non-zero exit status on any failure, bitmask polynomial evaluation (about 2x).

## Removed
* `Exp1/generator.py` (an 80-line stray copy of `random_effective_event`).
* `supplementary/static_topology.py` (superseded by the Part A integration).
* `generator.random_event` (legacy generator that could emit no-op events).
