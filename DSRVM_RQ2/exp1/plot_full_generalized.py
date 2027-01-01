#!/usr/bin/env python3
"""Create six publication-ready vector SVG diagrams from aggregate_results.json."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
from xml.sax.saxutils import escape

CLASSES = ("blackhole","loop","wrong_next_hop","waypoint","priority_shadowing","rewrite","link_failure","clean_control")
LABELS = {"blackhole":"Blackhole","loop":"Loop","wrong_next_hop":"Wrong next hop","waypoint":"Waypoint","priority_shadowing":"Priority shadowing","rewrite":"Rewrite","link_failure":"Link failure","clean_control":"Clean control"}
EVENTS = ("add","modify","remove","link_down","link_up")
EVENT_LABELS = {"add":"Rule add","modify":"Rule modify","remove":"Rule remove","link_down":"Link down","link_up":"Link up"}

def start(w,h,title,desc):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">',
      f'<title>{escape(title)}</title>',f'<desc>{escape(desc)}</desc>',
      '<style>text{font-family:Arial,Helvetica,sans-serif;fill:#20242a}.title{font-size:21px;font-weight:700}.subtitle{font-size:12px;fill:#505862}.tick{font-size:11px;fill:#505862}.label{font-size:12px}.small{font-size:10px}.value{font-size:11px;font-weight:600}.legend{font-size:11px}</style>',
      '<rect width="100%" height="100%" fill="#fff"/>']

def txt(x,y,s,cls="label",anchor=None):
    a=f'class="{cls}" x="{x}" y="{y}"'
    if anchor: a+=f' text-anchor="{anchor}"'
    return f'<text {a}>{escape(str(s))}</text>'

def rect(x,y,w,h,color,stroke="#fff",sw=1):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="2" fill="{color}" stroke="{stroke}" stroke-width="{sw}"/>'

def line(x1,y1,x2,y2,color="#48515b",sw=1):
    return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{color}" stroke-width="{sw}"/>'

def axes(p,left,top,w,h,ymax,ticks=5):
    for i in range(ticks+1):
        v=ymax*i/ticks; y=top+h-h*i/ticks
        p.append(line(left,y,left+w,y,"#e3e7ec"))
        p.append(txt(left-9,y+4,f"{v:.0f}","tick","end"))
    p.extend([line(left,top,left,top+h),line(left,top+h,left+w,top+h)])

def save(p,path):
    p.append("</svg>"); path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text("\n".join(p)+"\n",encoding="utf-8")

def part_a(a,out):
    rows=a["partA"]["per_class"]; w,h=1050,555; L,T,PW,PH=90,100,900,330
    p=start(w,h,"Part A: fault-class outcomes","Oracle-confirmed violations, DSRVM detections and clean controls across eight fault classes.")
    p += [txt(45,40,"Part A — fault-directed semantic checks","title"),txt(45,65,"Five seeds; 125 scenarios per class","subtitle")]
    axes(p,L,T,PW,PH,125,5); colors=("#4e79a7","#59a14f","#bab0ab"); band=PW/8; bw=24
    for i,k in enumerate(CLASSES):
        r=rows[k]; vals=(r["oracle_invalid"],r["dsrvm_invalid"],r["instances"]-r["oracle_invalid"])
        x=L+i*band+band*.16
        for j,v in enumerate(vals):
            bh=PH*v/125; bx=x+j*(bw+4); by=T+PH-bh
            p.append(rect(bx,by,bw,bh,colors[j]))
            if v: p.append(txt(bx+bw/2,by-7,v,"value","middle"))
        p.append(txt(L+i*band+band/2,T+PH+24,LABELS[k],"small","middle"))
    legends=(("Oracle-confirmed violations",colors[0]),("DSRVM detections",colors[1]),("Clean controls",colors[2]))
    x=100
    for label,color in legends:
        p.append(rect(x,480,13,13,color)); p.append(txt(x+20,491,label,"legend")); x+=285
    save(p,out/"fig_rq1_partA_fault_classes.svg")

def events_chart(a,out):
    vals=a["partB"]["event_hist"]; total=a["totals"]["partB_events"]; w,h=950,470; L,T,PW,PH=95,95,800,285
    ymax=math.ceil(max(vals.values())/100)*100
    p=start(w,h,"Part B: runtime event distribution","Counts and shares of effective state-changing events.")
    p += [txt(45,40,"Part B — runtime event distribution","title"),txt(45,65,f"{total:,} effective events across 250 independent scenarios","subtitle")]
    axes(p,L,T,PW,PH,ymax,5); band=PW/5; colors=("#4e79a7","#f28e2b","#59a14f","#e15759","#76b7b2")
    for i,k in enumerate(EVENTS):
        v=vals[k]; bh=PH*v/ymax; x=L+i*band+(band-76)/2; y=T+PH-bh
        p.append(rect(x,y,76,bh,colors[i])); p.append(txt(x+38,y-8,f"{v:,}","value","middle"))
        p.append(txt(x+38,T+PH+25,EVENT_LABELS[k],"label","middle"))
        p.append(txt(x+38,T+PH+43,f"{100*v/total:.1f}%","small","middle"))
    save(p,out/"fig_rq1_partB_event_distribution.svg")

def dynamic_chart(a,out):
    d=a["partB"]["dynamic_coverage"]; buckets=("added","modified","removed"); names=("Added","Modified","Removed")
    series=(("General match AST rules","general_match_ast_rules","#4e79a7"),("Rules with general rewrite bits","general_rewrite_rules","#f28e2b"))
    w,h=900,485; L,T,PW,PH=100,95,720,290; ymax=max(x["rules"] for x in d.values())
    p=start(w,h,"Dynamic generalized-feature coverage","Counts among added, modified and removed rule versions.")
    p += [txt(45,40,"Dynamic updates — generalized-feature coverage","title"),txt(45,65,"Coverage is counted on the rule version seen at each event","subtitle")]
    axes(p,L,T,PW,PH,ymax,5); band=PW/3; bw=42
    for i,k in enumerate(buckets):
        row=d[k]; x0=L+i*band+32
        for j,(label,key,color) in enumerate(series):
            v=row[key]; bh=PH*v/ymax; x=x0+j*(bw+12); y=T+PH-bh
            p.append(rect(x,y,bw,bh,color)); p.append(txt(x+bw/2,y-8,v,"value","middle"))
        p.append(txt(L+i*band+band/2,T+PH+25,f"{names[i]} ({row['rules']:,})","label","middle"))
    p.append(rect(115,450,13,13,series[0][2])); p.append(txt(135,461,series[0][0],"legend"))
    p.append(rect(445,450,13,13,series[1][2])); p.append(txt(465,461,series[1][0],"legend"))
    save(p,out/"fig_rq1_dynamic_feature_coverage.svg")

def verdicts_chart(a,out):
    v=a["partB"]["verdict_hist"]; valid=v["VALID"]; invalid=v["INVALID"]; total=valid+invalid
    w,h=850,310; p=start(w,h,"Part B: verdict distribution","Share of VALID and INVALID verdicts across all evaluated states.")
    p += [txt(45,42,"Part B — verdict distribution","title"),txt(45,67,"INVALID denotes an intent violation, not a detector disagreement","subtitle")]
    x,y,bw,bh=90,130,670,58; vw=bw*valid/total
    p += [rect(x,y,vw,bh,"#59a14f"),rect(x+vw,y,bw-vw,bh,"#e15759")]
    p.append(txt(x+vw/2,y+36,f"VALID {valid:,} ({100*valid/total:.1f}%)","value","middle"))
    p.append(txt(x+vw+(bw-vw)/2,y+36,f"INVALID {invalid:,} ({100*invalid/total:.1f}%)","value","middle"))
    p.append(txt(x,225,f"Total evaluated states: {total:,}","label"))
    p.append(txt(x,250,"INVALID states are expected when the current forwarding state violates a sampled intent.","small"))
    save(p,out/"fig_rq1_partB_verdicts.svg")

def seed_chart(a,out):
    seeds=a["per_seed"]["partA"]; vals=[x["coverage"]["rules_general_match"]/x["coverage"]["rules"]*100 for x in seeds]
    w,h=900,440; L,T,PW,PH=100,95,700,250; ymax=max(50,math.ceil(max(vals)/5)*5)
    p=start(w,h,"Per-seed generalized match coverage","General match AST share of non-table-miss rules in each Part A seed.")
    p += [txt(45,40,"Part A — per-seed generalized match coverage","title"),txt(45,65,"Share of non-table-miss rules using general Boolean match ASTs","subtitle")]
    for i in range(6):
        v=ymax*i/5; y=T+PH-PH*i/5
        p.append(line(L,y,L+PW,y,"#e3e7ec")); p.append(txt(L-10,y+4,f"{v:.0f}%","tick","end"))
    p += [line(L,T,L,T+PH),line(L,T+PH,L+PW,T+PH)]
    step=PW/5
    for i,v in enumerate(vals):
        x=L+step*(i+.5); y=T+PH-PH*v/ymax
        p.append(line(x,T+PH,x,y,"#4e79a7",3)); p.append(f'<circle cx="{x}" cy="{y}" r="7" fill="#4e79a7"/>')
        p.append(txt(x,y-12,f"{v:.1f}%","value","middle")); p.append(txt(x,T+PH+24,f"Seed {i+1}","label","middle"))
    save(p,out/"fig_rq1_seed_coverage.svg")

def pipeline_chart(out):
    w,h=1100,310
    p=start(w,h,"RQ1 reproducible analysis pipeline","Inputs are validated and aggregated into reports, tables, provenance and diagrams.")
    p += [txt(45,42,"RQ1 — reproducible analysis pipeline","title"),txt(45,67,"Post-processing stage; the experiment itself is not rerun","subtitle")]
    boxes=[(45,120,190,105,"Raw outputs",("10 seed JSON files","3 auxiliary checks")),(285,120,210,105,"Strict validation",("Profile and quota checks","Failure/counter checks")),(545,120,210,105,"Aggregation",("Per-class and event totals","Coverage and provenance")),(805,105,245,135,"Generated artifacts",("Markdown and LaTeX","CSV and aggregate JSON","Hashes and SVG diagrams"))]
    for x,y,bw,bh,title,sub in boxes:
        p.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="9" fill="#f5f7fa" stroke="#66717d" stroke-width="1.4"/>')
        p.append(txt(x+bw/2,y+30,title,"label","middle"))
        for j,s in enumerate(sub): p.append(txt(x+bw/2,y+57+j*18,s,"small","middle"))
    for x1,x2 in ((235,285),(495,545),(755,805)):
        p.append(line(x1,172,x2-9,172,"#48515b",2))
        p.append(f'<path d="M {x2-9} 166 L {x2} 172 L {x2-9} 178" fill="none" stroke="#48515b" stroke-width="2"/>')
    p.append(txt(550,275,"All artifacts are derived from the same validated input set.","subtitle","middle"))
    save(p,out/"fig_rq1_analysis_pipeline.svg")

def main():
    ap=argparse.ArgumentParser(description="Generate SVG figures for full generalized RQ1.")
    ap.add_argument("--results-dir",type=Path,default=Path("results/full-generalized-v1"))
    ap.add_argument("--aggregate",type=Path,default=None)
    ap.add_argument("--out-dir",type=Path,default=None)
    args=ap.parse_args(); folder=args.results_dir.resolve()
    agg_path=args.aggregate.resolve() if args.aggregate else folder/"aggregate_results.json"
    out=(args.out_dir or folder/"diagrams").resolve()
    try:
        agg=json.loads(agg_path.read_text(encoding="utf-8"))
        if agg.get("experiment")!="full-generalized-v1": raise ValueError("Wrong experiment profile")
        if agg.get("validation",{}).get("overall")!="PASS": raise ValueError("Aggregate not validated")
        part_a(agg,out); events_chart(agg,out); dynamic_chart(agg,out)
        verdicts_chart(agg,out); seed_chart(agg,out); pipeline_chart(out)
        print(f"Generated six SVG figures in {out}")
        return 0
    except (OSError,json.JSONDecodeError,KeyError,ValueError,TypeError) as exc:
        print(f"[RQ1 plotting] FAIL: {exc}"); return 1

if __name__=="__main__": raise SystemExit(main())
