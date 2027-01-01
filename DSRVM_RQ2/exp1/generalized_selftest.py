"""Deterministic conformance test for general Boolean semantics and device decomposition."""
from __future__ import annotations
import argparse, json
from pathlib import Path
import checks, dsrvm, oracle, invariants, generator
from common import Context, Rule, Snapshot, default_link, with_table_miss, with_fields


def assert_snapshot(ctx, snap):
    composed = dsrvm.forwarding(ctx, snap)
    monolithic = dsrvm.forwarding_monolithic(ctx, snap)
    procedural = oracle.forwarding_procedural(ctx, snap)
    assert composed == monolithic, "device-composed forwarding differs from monolithic"
    assert composed == procedural, "DSRVM forwarding differs from procedural oracle"
    bad, relation_bad = checks.decomposition_mismatches(ctx, snap)
    assert not bad and not relation_bad, "device relation composition differs"
    failures = (invariants.check_disjointness(ctx, snap)
                + invariants.check_sum_is_chi(ctx, snap)
                + invariants.check_encoding(ctx, snap, exhaustive=True))
    assert not failures, "; ".join(failures[:5])
    return composed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    ctx = Context(4, ["sw1", "sw2", "sw3"], [["p1","p2"],["p1","p2"],["p1","p2"]])
    physical = {(0,ctx.ports_of[0][0]):1,(0,ctx.ports_of[0][1]):2,
                (1,ctx.ports_of[1][0]):2,(1,ctx.ports_of[1][1]):0,
                (2,ctx.ports_of[2][0]):0,(2,ctx.ports_of[2][1]):1}
    link = default_link(ctx, physical)
    predicate = ("xor", ("and",("bit",0),("not",("bit",1))),
                 ("or",("bit",2),("and",("bit",3),("bit",0))))
    rewrite = (("and",("bit",0),("not",("bit",1))),
               ("xor",("bit",1),("bit",2)),
               ("ite",("bit",0),("bit",1),("const",1)),
               ("or",("bit",2),("not",("bit",3))))
    r0 = Rule(rid=10,device=0,match_lits=(),match_alt=(),match_expr=predicate,
              rewrite=rewrite,port=ctx.ports_of[0][0],priority=20)
    r1 = Rule(rid=20,device=1,match_lits=(),match_expr=("ite",("bit",0),
              ("or",("bit",1),("bit",2)),("not",("bit",3))),
              rewrite=(("xor",("bit",0),("bit",2)),("bit",1),("bit",2),("bit",3)),
              port=ctx.ports_of[1][0],priority=10)
    snap=Snapshot(rules=with_table_miss(ctx,(r0,r1)),link=dict(link),physical=dict(physical))
    checks_run={}
    assert_snapshot(ctx,snap)
    checks_run["general_match_and_rewrite_ast"]=True
    checks_run["independent_oracle_and_monolithic_equivalence"]=True
    checks_run["exhaustive_transition_encoding"]=True
    legacy_rewrite_rule = with_fields(r0, rewrite=generator.identity_rewrite(ctx.b))
    checks_run["generalized_rewrite_coverage_classifier"] = (
        generator.general_rewrite_output_bits(legacy_rewrite_rule) == 0
        and generator.general_rewrite_output_bits(r0) > 0
        and generator.general_rewrite_output_bits(r1) > 0
    )

    verifier=dsrvm.DeviceVerifier(ctx,snap)
    assert verifier.forwarding()==dsrvm.forwarding(ctx,snap)
    checks_run["initial_device_composition"]=True

    p0=ctx.ports_of[0][0]
    down=dict(snap.link); down[(0,p0)]=ctx.sink
    snap1=Snapshot(rules=snap.rules,link=down,physical=dict(snap.physical))
    assert verifier.update(snap1,("link_down",0,p0))==1
    assert verifier.forwarding()==assert_snapshot(ctx,snap1)
    up=dict(snap1.link); up[(0,p0)]=snap1.physical[(0,p0)]
    snap2=Snapshot(rules=snap1.rules,link=up,physical=dict(snap1.physical))
    assert verifier.update(snap2,("link_up",0,p0))==1
    assert verifier.forwarding()==assert_snapshot(ctx,snap2)
    checks_run["dynamic_link_down_up"]=True

    old=next(x for x in snap2.rules if x.rid==10)
    modified=with_fields(old,
        match_expr=("or",("and",("bit",0),("bit",2)),("xor",("bit",1),("bit",3))),
        rewrite=(("ite",("bit",0),("bit",2),("bit",1)),("not",("bit",2)),
                 ("bit",0),("xor",("bit",2),("bit",3))))
    rules3=with_table_miss(ctx,tuple(modified if x.rid==old.rid else x for x in snap2.rules))
    snap3=Snapshot(rules=rules3,link=dict(snap2.link),physical=dict(snap2.physical))
    assert verifier.update(snap3,("modify",old,modified))==1
    assert verifier.forwarding()==assert_snapshot(ctx,snap3)
    checks_run["dynamic_general_rule_modify"]=True

    added=Rule(rid=99,device=2,match_lits=(),
        match_expr=("and",("bit",0),("not",("bit",2))),
        rewrite=(("bit",1),("xor",("bit",0),("bit",3)),("const",1),("bit",3)),
        port=ctx.ports_of[2][0],priority=7)
    snap4=Snapshot(rules=with_table_miss(ctx,snap3.rules+(added,)),
                   link=dict(snap3.link),physical=dict(snap3.physical))
    assert verifier.update(snap4,("add",added))==1
    assert verifier.forwarding()==assert_snapshot(ctx,snap4)
    snap5=Snapshot(rules=with_table_miss(ctx,tuple(x for x in snap4.rules if x.rid!=99)),
                   link=dict(snap4.link),physical=dict(snap4.physical))
    assert verifier.update(snap5,("remove",added))==1
    assert verifier.forwarding()==assert_snapshot(ctx,snap5)
    checks_run["dynamic_rule_add_remove"]=True

    result={"all_passed":all(checks_run.values()),"checks":checks_run,
            "device_fragments_initial":len(ctx.dsink),
            "device_fragments_recompiled_by_updates":verifier.recompiled_fragments-len(ctx.dsink),
            "states_per_snapshot":len(list(ctx.all_states())),
            "oracle":"independent recursive procedural evaluator"}
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        args.out.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    return 0 if result["all_passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
