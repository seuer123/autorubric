"""Prospective nested prefix sensitivity analysis. For short pools do not fill or duplicate records."""
import json
from pathlib import Path
from compare import BASE, V3, evaluate, filehash, inputs, js, save


def prefix_freeze():
    save(BASE/"prefix_design.lock.json",{"primary_design_sha256":filehash(BASE/"design.lock.json"),
        "script_sha256":filehash(Path(__file__)),"sizes":[4,6,8,10],
        "rule":"Use the producer's original order, first n candidates only. For insufficient pool or absent task keep the task in requested denominator and mark tier unavailable. Same selectors and witness definitions as main frozen audit. No outcome access or search."})


def run():
    prefix_freeze();rows=[]
    for cohort,path in inputs():
        d=js(path)
        p=V3/"pools/generation"/(path.stem+".json")
        pool=js(p)["support_pool"] if p.is_file() else d["support_pool"]
        assert pool[:4]==d["support_pool"]
        old_coverage=None;old_grounded=None
        for n in [4,6,8,10]:
            r={"task_id":path.stem,"size":n,"available":len(pool)>=n}
            if len(pool)>=n:
                out,_=evaluate(path.stem,pool[:n],{p["id"] for p in d["policy"]})
                if n==4:old_coverage,old_grounded=out["coverage_pair"],out["grounded_pair"]
                r.update(coverage_pair=out["coverage_pair"],grounded_pair=out["grounded_pair"],summary=out["summary"],
                    coverage_changes_from_four=out["coverage_pair"]!=old_coverage,grounded_changes_from_four=out["grounded_pair"]!=old_grounded)
            rows.append(r)
    result={}
    for n in [4,6,8,10]:
        avail=[r for r in rows if r["size"]==n and r["available"]]
        result[n]={"requested":16,"available":len(avail),"unavailable":16-len(avail),
                   "coverage_changes_from_four":sum(r["coverage_changes_from_four"] for r in avail),
                   "grounded_changes_from_four":sum(r["grounded_changes_from_four"] for r in avail),
                   "totals":{k:sum(r["summary"][k] for r in avail) for k in avail[0]["summary"]} if avail else {}}
    save(BASE/"prefix_results.json",{"design_sha256":filehash(BASE/"prefix_design.lock.json"),"groups":result,"rows":rows})
    print("verified",len(rows),"task/tier positions")


if __name__=="__main__":
    import sys
    if sys.argv[1:]==["freeze"]:prefix_freeze()
    elif sys.argv[1:]==["audit"]:run()
    else:raise SystemExit("freeze or audit")
