# Tulkun diagnostic investigation and baseline retirement

**Status:** Archived diagnostic investigation; excluded from the active DSRVM external-baseline comparison.

**Pinned upstream:** [sngroup-xmu/ddpv-public](https://github.com/sngroup-xmu/ddpv-public), commit **e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326**.

**Decision:** Do not use Tulkun correctness results or timing measurements in the DSRVM article's active baseline comparison. Retain the patches, scripts, logs, and smoke outputs as a transparent record of the attempted integration and the unresolved correctness discrepancy.

## 1. Executive summary

We attempted to integrate the pinned Tulkun implementation as an external incremental data-plane reachability verifier. The effort uncovered several independent obstacles:

1. An asynchronous update path can throw a NullPointerException when a null-action CIB collection is absent.
2. The pinned prefix trie records inserted rules but is not updated when a rule is deleted from the active rule list. Reinserting an affected prefix can therefore encounter stale trie entries.
3. The native modify path and the text-level DROP representation do not behave as the adapter initially assumed. We avoided the native modify path and changed the exported DROP representation to use Tulkun's implicit default DROP for this workload.
4. The first attempt to obtain a final live result snapshot reported every internal node, not only endpoint-level ingress results. That instrumentation produced repeated local results and was not a valid endpoint-pair snapshot.
5. After correcting the reporting boundary and requiring exactly one result per endpoint pair, the live incremental result still disagreed with both DSRVM and Tulkun's independent clean-state final-FIB check.

The final v4 smoke run is the decisive retirement evidence. Across three measured repetitions, Tulkun processed all 26 primitive updates, emitted 56 unique ingress results per run, and showed no asynchronous runtime exceptions or rejected-update warnings. The result was stable across repeats. Nevertheless, **14 of 56 live incremental endpoint-pair verdicts disagreed with DSRVM in every repeat**, while a separate clean-state verification of the exported final FIB matched DSRVM on all 56 pairs.

This prevents us from certifying that the final live state reached by Tulkun's incremental update sequence is semantically equivalent to a clean verification of the resulting FIB. Therefore, Tulkun cannot be used as a trustworthy correctness or performance baseline for this experiment.

This is a benchmark-specific conclusion about the pinned source revision, the adapter, the workload, and the observed live/static disagreement. It is **not** proof that every Tulkun version or every use of its published algorithm is incorrect. The local patches were not accepted upstream, and the investigation did not isolate the final 14-pair discrepancy to one specific internal algorithm defect.

## 2. Scope and comparison contract

The diagnostic workload was a k=4 fat-tree, seed 1, batch size 4. It queried ordered pairs of edge switches and used one destination /24 per destination edge. The Tulkun Planner query followed the pinned evaluator's path convention: existence of at least one path with length bounded by shortest-path length plus two. This is a constrained endpoint-pair reachability comparison, not an equivalence test over every packet header, all path lengths, or every possible network topology.

For the final v3/v4 diagnostic sequence, the exporter derived 26 one-rule primitive events from the DSRVM workload. The same derived primitive stream was supplied to DSRVM for the reachability reference. The runner expected 56 ordered endpoint-pair results. The final smoke used one warmup and three measured repetitions.

The independent static check starts a fresh Tulkun verifier on the fully derived final FIB under the generated rule_final directory and invokes BurstEvaluator. It is deliberately separate from the live incremental run. Agreement of the static check with DSRVM validates the exported final-FIB interpretation for this test; it does not establish that the live incremental verifier reached that state correctly.

## 3. Source-level and interface findings

All source findings below refer to the pinned upstream commit, not to a moving upstream branch.

### 3.1 Null-action CIB collection can be absent

In Node.updateByChange(), the original source obtains a collection using actionToCib.get(ForwardAction.getNullAction()) and passes that value directly to oldCibs.addAll(...). When the map has no entry for the null action, Vector.addAll(null) throws a NullPointerException.

The uploaded initial combined smoke log records the exception through SimulationRunner.awaitFinished(). The stack trace points to Node.updateByChange() at the addAll call. This is an asynchronous worker exception; a process exit code by itself was therefore not a sufficient success criterion.

**Attempted repair:** the v2 compatibility patch builds a separate collection of CIB tuples, adds the old-action tuples when present, and adds null-action tuples only when that collection exists and is not the same object. Later smoke runs report zero captured asynchronous runtime exceptions. This repair removed the observed exception in the tested runs; it did not resolve the final live/static result discrepancy.

Pinned source: [Node.java at the tested commit](https://github.com/sngroup-xmu/ddpv-public/blob/e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326/src/main/java/org/sngroup/verifier/Node.java).

### 3.2 Prefix trie is not synchronized with rule deletion

The original Trie.addAndGetAllOverlappingWith() inserts a rule into the trie. In the pinned Device.identifyChangesDelete() implementation, the deleted rule is removed from the active rules list and rule2Rule map, but the corresponding trie entry is not removed. The trie can consequently retain a rule that is no longer active. A later insertion or replacement involving the same prefix can query an index containing stale rule objects.

**Attempted repair:** the v2 patch added Trie.remove(Rule) and invokes it from Device.identifyChangesDelete() before the rule is removed from the active list. Empty trie nodes are retained; only the rule reference is removed.

This is a source-audit finding and a plausible update-index consistency defect. The smoke sequence after this change still failed the final correctness comparison. The experiments did not isolate the trie repair with a dedicated minimal Java regression test that proves it is the cause of any particular endpoint-pair mismatch; we therefore do not attribute the remaining discrepancy specifically to the trie.

Pinned sources: [Trie.java](https://github.com/sngroup-xmu/ddpv-public/blob/e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326/src/main/java/org/sngroup/verifier/Trie.java) and [Device.java](https://github.com/sngroup-xmu/ddpv-public/blob/e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326/src/main/java/org/sngroup/verifier/Device.java).

### 3.3 Native modify path is unsuitable for repeated updates in this integration

The pinned Device.modifyRule() implementation calls the delete and insert change-identification paths. The delete path removes the old rule from the active rule list and the rule2Rule map. The modify implementation does not call the ordinary insertion helper that adds the replacement to the active rule list. A subsequent native modify can therefore be rejected because the replacement is not found in that list.

The initial logs contain warnings that attempted modifications refer to rules that do not exist or are default rules. These warnings, together with the source path, led us to avoid the native modify command in the adapter.

**Adapter workaround:** route-to-route replacement is expressed as a delete followed by an insert, and the same primitive sequence is applied to DSRVM. This makes the event boundary explicit and avoids relying on the problematic native modify path. It is a workload adapter, not a repair of Tulkun's native modify implementation.

### 3.4 Textual DROP is not parsed as a native DROP action

The text input representation initially used a line with an output port named drop. In the pinned parser, this is interpreted as an ordinary ALL forwarding action whose output-port name is literally drop; it is not Tulkun's null-action/DROP representation.

**Adapter workaround:** the exporter omits the explicit default-drop line and allows Device.readRules() to create Tulkun's implicit default DROP. For this experiment's exact destination /24 forwarding rules, a transition to no specific route is represented by deleting that route so packet processing falls through to the implicit default DROP. Restoring a route is represented by inserting it. Route-to-route changes remain delete followed by insert.

This transformation was validated only for the workload and rule model described here. It should not be generalized to arbitrary policies without a separate semantic proof.

## 4. Chronology of attempted fixes and smoke runs

All run artifacts below are committed under DSRVM_RQ2/exp2/output/ on the exp/rq2-external-comparison branch. The early runs are diagnostic iterations, not a uniform performance series: the primitive event count and adapter semantics changed during the investigation.

| Stage / artifact | What was changed or tested | Recorded outcome | Interpretation |
|---|---|---|---|
| external-baselines-smoke-flash-tulkun-v2 | Initial combined Flash/Tulkun integration attempt | Tulkun stderr contains repeated asynchronous NullPointerException traces from Node.updateByChange() at Vector.addAll; modify warnings also appear. Output validation was incomplete. | Not a valid baseline run. Demonstrated that process completion alone could conceal asynchronous update failures. |
| external-baselines-smoke-tulkun-nullguard-v2 | Null-action CIB guard added | 22 primitive events and 22 update-task timing entries per measured repeat; the comparison still reported 8 mismatches. | The observed asynchronous exception was no longer captured, but correctness had not been established. This run used an earlier adapter sequence. |
| external-baselines-smoke-tulkun-primitive-v1 | Primitive update replay | 42 primitive events and 42 per-event timing entries per repeat; 56 pair results were emitted, with a 14-pair comparison discrepancy. | The event translation was still evolving. These figures are not directly comparable with the later 26-event stream. |
| external-baselines-smoke-tulkun-implicit-drop-v2 | Avoided fake text-level DROP action and used implicit default DROP; replacements represented by primitive delete/insert operations | 26 events and 26 timing entries per repeat; 56 endpoint-pair keys; 14 comparison discrepancies; no captured asynchronous exceptions or rejected-update warnings. | Corrected an interface/encoding mismatch, but the live result comparison still failed. |
| external-baselines-smoke-tulkun-trie-fix-v1 | Added trie deletion maintenance in addition to the CIB guard | 26 events and 26 timing entries per repeat; 56 pair results; 14 comparison discrepancies; no captured asynchronous exceptions or rejected-update warnings. | The trie maintenance did not resolve the observed comparison failure. This was still based on incremental-log output, not a coherent final snapshot. |
| external-baselines-smoke-tulkun-live-snapshot-v1 (v3 instrumentation) | Added a final reporting sweep, but called showResult() on every internal node | Each measured run's marker block contained 1,472 invariant lines for 56 endpoint-pair queries. A last-record-wins reduction showed 3 mismatches; the independent static final-FIB check matched 56/56. | Invalid snapshot method: it mixed endpoint-level and intermediate-node results. The three deduplicated mismatches must not be reported as a valid live-state result. |
| external-baselines-smoke-tulkun-ingress-v1 (v4 instrumentation) | Restricted the sweep to ingress nodes, added completeness checks and strict one-record-per-pair validation | Three measured repeats each emitted 56 ingress results for 56 expected pairs. Results were stable. All 26 update timing entries were present; no asynchronous exceptions or rejected-update warnings were captured. The live check had 14 mismatches in each repeat; the separate clean final-FIB check matched 56/56. | Valid endpoint-level output validation still failed the live-state correctness gate. This is the basis for retirement. |

### Notes on the v3 reporting error

The v3 patch added SimulationRunner.showAllResults(), iterating over every node in every device. Tulkun's own normal reporting path emits endpoint-level verdicts when ingress nodes have received results from their successors. The v3 sweep instead printed local results for internal graph nodes as well. The 1,472-line block contained repeated and conflicting local results for the same textual endpoint-pair invariant. The parser's last-record-wins behavior then hid that distinction.

The v3 result was therefore not a valid 56-pair final snapshot. The v4 change was specifically intended to correct this diagnostic method; it should not be described as a further repair of Tulkun's verification algorithm.

### Notes on the v4 ingress-only result

The v4 patch adds Node.showIngressResult(), verifies that the node is an ingress node, requires hasResult, and checks that the ingress node has received successor results. The runner calls it only for Device.srcNodes, checks the reported ingress count, and rejects duplicate, missing, malformed, or unexpected endpoint-pair records.

In each v4 measured repeat, the live incremental result was false where DSRVM reported true for these 14 ordered pairs:

- Destination edge-0-0: edge-0-1, edge-1-0, edge-1-1, edge-2-0, edge-2-1, edge-3-0, and edge-3-1 as sources.
- Destination edge-2-1: edge-0-0, edge-0-1, edge-1-0, edge-1-1, edge-2-0, edge-3-0, and edge-3-1 as sources.

For the same test, the independent BurstEvaluator run over the exported rule_final/ FIB agreed with DSRVM on all 56 pairs. Thus the discrepancy is between the live incremental verification result and the clean-state result for the derived final FIB. It is repeatable in this smoke test, but the experiment does not isolate whether its cause is in Tulkun's incremental propagation, the operation semantics, a remaining adapter assumption, or some interaction between these components.

The v4 stderr files also contain the configuration message "the latency file is not exists." This warning did not appear in the runner's asynchronous-exception or rejected-update counters, and it is not the basis of the retirement decision. It is nevertheless part of the recorded environment and should be resolved or documented before any future timing experiment.

## 5. Why the baseline was abandoned

The external comparison requires semantic correctness before performance can be interpreted. By v4, the following operational checks passed for this one smoke workload:

- all 26 primitive updates were processed;
- each measured repeat produced exactly 56 ingress results for 56 expected endpoint pairs;
- results were stable across the three measured repeats;
- the runner captured all 26 per-event timing entries;
- no asynchronous runtime exceptions or rejected-update warnings were captured;
- the independent clean-state check completed and matched DSRVM on all 56 pairs.

However, the central live-state correctness condition did not pass: 14/56 pairs disagreed in every measured repeat. The clean-state result matching DSRVM while the live incremental result does not means we cannot certify that Tulkun's incremental execution reached the same effective state as a fresh verification of the final FIB.

Consequently:

- Tulkun is excluded from the active baseline list and all full benchmark matrices.
- Do not use Tulkun's smoke wall time, per-event times, or sampled RSS as comparative performance evidence in the article.
- Do not report the v3 three-mismatch result as a valid endpoint-level snapshot.
- Do not claim that the v4 result proves a general defect in the Tulkun paper or algorithm.
- Retain the code patches, scripts, generated configurations, workloads, JSON summaries, and stdout/stderr logs as diagnostic evidence.
- Any future attempt to reintroduce Tulkun must first isolate the earliest event at which the live incremental state diverges from a clean-state verification of the corresponding intermediate FIB, and must pass the complete correctness gate on more than one workload.

The 1.29-second median process wall time in the v4 smoke JSON, the per-event timing values, and the sampled memory values are retained only so that the diagnostic run is reproducible. They must not be used to rank Tulkun against DSRVM or the other baselines because the correctness gate failed.

## 6. Suggested article wording

The following wording is suitable for the experimental-methodology or baseline-selection section. It deliberately describes the tested implementation and evidence without making an unsupported general claim about Tulkun.

> We also investigated Tulkun using the pinned upstream revision e6be5ef. The integration exposed update-path and interface issues in the tested source revision, including a null-action CIB dereference, stale prefix-trie membership after rule deletion, an unsuitable native modify path for repeated replacements, and a text-level DROP representation that did not map to Tulkun's native DROP action. We introduced local compatibility patches for the CIB and trie handling and adapted the workload to explicit primitive delete/insert operations and Tulkun's implicit default DROP. We then corrected our final-state instrumentation: an initial all-node reporting sweep included intermediate-node results, so its output was discarded; an ingress-only sweep with strict one-result-per-pair validation was used instead. In three measured k=4 smoke repetitions, the corrected sweep returned 56 stable endpoint-pair results after all 26 primitive updates, without captured asynchronous exceptions or rejected-update warnings. Nevertheless, 14 of the 56 live incremental reachability results disagreed with DSRVM in every repetition, whereas an independent clean-state verification of the exported final FIB agreed with DSRVM on all 56 pairs. Because the live incremental result could not be reconciled with the clean final-state result, we excluded Tulkun from the active correctness and performance comparison. This finding is limited to the pinned revision, workload, and adapter used in our experiment; it is not a claim that all versions or configurations of Tulkun are incorrect.

Do not state that Tulkun was "fixed" or that the local changes are validated upstream. The source patches address specific observations, but the final live-state mismatch remained unresolved.

## 7. Reproducibility artifacts

All paths below are relative to DSRVM_RQ2/exp2/ on branch exp/rq2-external-comparison.

### Source pin and patch history

- Upstream source pin: vendor/tulkun at e6be5ef0c10c9b3698edd3d1cddd34d8c2fbc326.
- v2 compatibility patch: external_baselines/patches/tulkun-compatibility-v2.patch.
- v3 reporting patch: external_baselines/patches/tulkun-compatibility-v3.patch.
- v4 ingress-only patch: external_baselines/patches/tulkun-compatibility-v4.patch.
- Local patch/build/restore helper: patch_tulkun_v4_local.sh.
- Protocol summary: external_baselines/COMPARISON_PROTOCOL.md.
- Baseline setup notes: external_baselines/README.md.

The patches are local diagnostic changes against the pinned source. They are not upstream releases.

### Smoke output directories

- output/external-baselines-smoke-flash-tulkun-v2/ — initial asynchronous exception and modify-warning evidence.
- output/external-baselines-smoke-tulkun-nullguard-v2/ — post-null-CIB-guard smoke.
- output/external-baselines-smoke-tulkun-primitive-v1/ — earlier 42-event primitive replay.
- output/external-baselines-smoke-tulkun-implicit-drop-v2/ — implicit-DROP adapter run.
- output/external-baselines-smoke-tulkun-trie-fix-v1/ — trie deletion maintenance run.
- output/external-baselines-smoke-tulkun-live-snapshot-v1/ — v3 all-node snapshot; retain as a failed instrumentation attempt.
- output/external-baselines-smoke-tulkun-ingress-v1/ — v4 ingress-only snapshot and final retirement evidence.

For a paper audit, inspect the JSON summary together with the corresponding stdout/stderr logs and generated workload/configuration files. A completed process status alone is not a correctness pass.

## 8. Final status

**Tulkun is retired from the active DSRVM external-baseline comparison.** The investigation established concrete source/interface concerns, produced local compatibility and reporting patches, and documented why those attempts did not yield a validated live incremental result. The v4 14/56 live mismatch against a 56/56 clean-state match is the decisive reason for exclusion.