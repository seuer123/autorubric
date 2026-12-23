"""Read only development generation packets; no formal or Query file path is accepted."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

BASE=Path(__file__).resolve().parent
V2=BASE.parent
V1=V2.parent/"scale_v1"
sys.path.insert(0,str(V1))
from select_pairs import choose
from selector import extract, select, features


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load(p):
    return json.loads(p.read_bytes())


def compact(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()


def save(p,obj):
    value=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode()
    if p.exists():
        if p.read_bytes()!=value: raise ValueError("Frozen payload mismatch: "+p.name)
    else:p.write_bytes(value)


def sources():
    return [("scale_v1",p) for p in sorted((V1/"tool/generation").glob("*.json"))]+[("scale_v2_dev",p) for p in sorted((V2/"materials/generation").glob("*.json"))]


def paths():
    return {"protocol":BASE/"protocol.json","extractor":BASE/"selector.py","runner":Path(__file__),"tests":BASE/"test_selector.py",
            "coverage_selector":V1/"select_pairs.py","coverage_implementation":V1.parents[1]/"lab/coding_method.py"}


def freeze():
    pair=sources()
    assert (len(pair),len({p.stem for _,p in pair}))==(16,16)
    save(BASE/"design.lock.json",{"mode":"pre-support extraction freeze","implementation":{k:digest(p.read_bytes()) for k,p in paths().items()},
        "input_sha256":{p.stem:digest(p.read_bytes()) for _,p in pair},"policy_text_sha256":{d:{
          r["id"]:digest(r["text"].encode()) for r in load(next(p for _,p in pair if ("-"+d+"-") in p.stem))["policy"]}
          for d in ("airline","retail")}})


def run():
    locked=load(BASE/"design.lock.json")
    assert locked["implementation"]=={k:digest(p.read_bytes()) for k,p in paths().items()}
    sets=[]; timings=[]
    for part,path in sources():
        start=time.process_time_ns()
        body=path.read_bytes()
        task=path.stem
        assert digest(body)==locked["input_sha256"][task]
        d=json.loads(body);pool=d["support_pool"]
        assert set(d)=={"task_id","domain","policy","endpoint_policy_sources","endpoints","objective","objective_source","choose","support_pool"}
        assert task==d["task_id"] and len(pool)==4 and d["choose"]==2 and all(t["trajectory_id"].startswith("S-") for t in pool)
        root_policy={r["id"]:r["text"] for r in d["policy"]}
        assert locked["policy_text_sha256"][task.split("-")[1]]=={k:digest(v.encode()) for k,v in root_policy.items()}
        read_cost=time.process_time_ns()-start
        start=time.process_time_ns()
        coverage=choose(task,pool)["coverage"]
        coverage_cost=time.process_time_ns()-start
        start=time.process_time_ns()
        data={t["trajectory_id"]:extract(t,set(root_policy)) for t in pool}
        selected,why,pairs=select(data,coverage)
        cost=time.process_time_ns()-start
        for trace in pool:
            events={e["id"] for e in trace["events"]}
            for u in data[trace["trajectory_id"]]:
                assert u["object_id"] and u["policy_id"] in root_policy and len(u["event_ids"])>=2 and set(u["event_ids"])<=events
        subset=lambda ids:{k:data[k] for k in sorted(ids)}
        units=sum((len(v) for v in data.values()),0)
        sets.append({"source":part,"task_id":task,"coverage_pair":coverage,"selected_pair":selected,"decision":why,"different":coverage!=selected,
                     "units_found":units,"trajectories_with_units":sum(bool(u) for u in data.values()),"features_across_pool":len(set().union(*(features(v) for v in data.values()))),
                     "source_size_bytes":len(body),"compact_pool_bytes":len(compact(pool)),"common_pool_evidence_bytes":len(compact(data)),
                     "selected_evidence_bytes":len(compact(subset(selected))),"coverage_evidence_bytes":len(compact(subset(coverage))),
                     "policy_locators":{k:root_policy[k] for k in sorted({u["policy_id"] for v in data.values() for u in v})},
                     "candidate_units":data,"all_six_pairs":pairs})
        timings.append({"task_id":task,"read_cpu_ns":read_cost,"full_original_selector_cpu_ns":coverage_cost,"extra_extraction_and_selection_cpu_ns":cost})
    decisions=dict(Counter(t["decision"] for t in sets))
    facets=dict(Counter(x["facet"] for t in sets for v in t["candidate_units"].values() for x in v))
    summary=dict(tasks=len(sets),trajectories=4*len(sets),tasks_with_units=sum(t["units_found"]>0 for t in sets),
                 trajectories_with_units=sum(t["trajectories_with_units"] for t in sets),units=sum(t["units_found"] for t in sets),
                 different_from_coverage=sum(t["different"] for t in sets),fallback=sum(not t["different"] for t in sets),
                 decisions=decisions,units_by_facet=facets,
                 model_calls=0,model_tokens_consumed=0,bytes_by_kind={k:sum(t[k] for t in sets) for k in ("source_size_bytes","compact_pool_bytes","common_pool_evidence_bytes","selected_evidence_bytes","coverage_evidence_bytes")})
    results={"role":"Selection diagnostics only; zero outcomes, no Query, no effect comparison.","design_lock_sha256":digest((BASE/"design.lock.json").read_bytes()),"summary":summary,"tasks":sets}
    save(BASE/"diagnostics.json",results)
    if not (BASE/"cpu.json").exists():
        save(BASE/"cpu.json",{"measurement":"First run process_time_ns; old choose includes random/coverage/contrast implementation. Extra time is in addition to coverage for fallback.","per_task":timings,
             "sum_ns":{k:sum(t[k] for t in timings) for k in ("read_cpu_ns","full_original_selector_cpu_ns","extra_extraction_and_selection_cpu_ns")}})
    print(json.dumps(summary,ensure_ascii=False))


if __name__=="__main__":
    if sys.argv[1:]==["freeze"]:freeze()
    elif sys.argv[1:]==["audit"]:run()
    else:raise SystemExit("use freeze or audit")
