"""Support-only audit over two explicitly named source directories; takes no alternative input path."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time

from method import BASE, PRIORITY, apply
from compare import GS,V1,V3,filehash,js,save


def sources():
    return {"development16":V3/"pools/generation","fresh6":V3/"fresh/generation"}


def freeze():
    upstream=js(GS/"design.lock.json")
    assert filehash(GS/"selector.py")==upstream["implementation"]["extractor"]
    assert filehash(V1/"select_pairs.py")==upstream["implementation"]["coverage_selector"]
    assert filehash(V1.parents[1]/"lab/coding_method.py")==upstream["implementation"]["coverage_implementation"]
    files=[BASE/"protocol.json",BASE/"method.py",Path(__file__),BASE/"test_method.py",V3/"selection/compare.py",
           V3/"selection/design.lock.json",GS/"design.lock.json",GS/"selector.py",V1/"select_pairs.py",V1.parents[1]/"lab/coding_method.py"]
    root=V3.parents[1]
    save(BASE/"design.lock.json",{"mode":"freeze before seeing six fresh Support packets; old sixteen results known",
        "sha256":{str(f.relative_to(root)):filehash(f) for f in files}})


def summarize(rows,needed):
    def candidates(r):return [p for p in r["pairs"] if p["types"]]
    def base_pair(r):return next(p for p in r["pairs"] if p["ids"]==r["coverage_pair"])
    def sel(r):return next(p for p in r["pairs"] if p["ids"]==r["selected_pair"])
    return {"requested_tasks":needed,"available":len(rows),"unavailable":needed-len(rows),"total_support":sum(r["support_count"] for r in rows),
        "recognised_policy_tasks":sum(r["validated_policy"] for r in rows),"candidate_pairs":sum(len(r["pairs"]) for r in rows),
        "raw_opportunity_tasks":sum(bool(candidates(r)) for r in rows),
        "raw_witnessed_pairs":sum(len(candidates(r)) for r in rows),
        "raw_opportunities_by_type":{k:sum(any(k in p["types"] for p in candidates(r)) for r in rows) for k in PRIORITY},
        "witnesses_by_type_pairs":{k:sum(k in p["types"] for r in rows for p in candidates(r)) for k in PRIORITY},
        "witness_available_with_guard":sum(any(p["meets_guard"] for p in candidates(r)) for r in rows),
        "baseline_already_observes_witness":sum(bool(base_pair(r)["types"]) for r in rows),
        "selected_observes_witness":sum(bool(sel(r)["types"]) for r in rows),
        "changed_vs_coverage":sum(r["selected_pair"]!=r["coverage_pair"] for r in rows),
        "changed_with_full_baseline_feature_retention":sum(r["selected_pair"]!=r["coverage_pair"] and not sel(r)["baseline_features_lost"] for r in rows),
        "reasons":dict(Counter(r["decision"] for r in rows))}


def audit():
    freeze()
    expected={"development16":16,"fresh6":6}
    versions=js(GS/"design.lock.json")["policy_text_sha256"]
    seen=set(); grouping={};rows=[];timing=[]
    for cohort,where in sources().items():
        files=sorted(where.glob("*.json"))
        if len(files)!=expected[cohort]:raise SystemExit("Await producer's complete "+cohort+" Support release")
        section=[]
        for f in files:
            data=js(f);tid=data["task_id"];domain=data["domain"]
            assert set(data)=={"task_id","domain","policy","endpoint_policy_sources","endpoints","objective","objective_source","choose","support_pool"}
            assert tid==f.stem and tid not in seen and domain in versions and data["choose"]==2
            seen.add(tid); pool=data["support_pool"]
            assert len(pool)>=3 and len({t["trajectory_id"] for t in pool})==len(pool)
            assert all(t["trajectory_id"].startswith("S-") for t in pool)
            assert len({hashlib.sha256(json.dumps(t["events"],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).digest() for t in pool})==len(pool)
            policies={r["id"]:hashlib.sha256(r["text"].encode()).hexdigest() for r in data["policy"]}
            valid=policies==versions[domain]
            start=time.process_time_ns()
            result=apply(tid,pool,domain,set(policies),valid)
            ns=time.process_time_ns()-start
            timing.append({"task":tid,"cohort":cohort,"selector_total_cpu_ns":ns,"support_packet_bytes":f.stat().st_size})
            result.update(task_id=tid,cohort=cohort,domain=domain,source_packet_sha256=filehash(f),
                          support_count=len(pool),validated_policy=valid,candidate_ids=[t["trajectory_id"] for t in pool])
            section.append(result);rows.append(result)
        grouping[cohort]=summarize(section,expected[cohort])
    save(BASE/"results.json",{"design_sha256":filehash(BASE/"design.lock.json"),"groups":grouping,"tasks":rows})
    save(BASE/"selected_pairs.json",{"rows":[{k:r[k] for k in ("cohort","task_id","domain","coverage_pair","selected_pair","decision","source_packet_sha256")} for r in rows]})
    if not (BASE/"cpu.json").exists(): save(BASE/"cpu.json",{"measurement":"First local selection run; no model tokens.","rows":timing})
    print(json.dumps(grouping))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("mode",choices=["freeze","audit"]);op=p.parse_args()
    if op.mode=="freeze":freeze()
    else:audit()
