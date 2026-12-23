"""Read only the indicated old and expanded Support packets; use source-grounded diagnostic definitions."""
from collections import Counter
from itertools import combinations
import hashlib
import json
from pathlib import Path
import re
import sys
import time

BASE=Path(__file__).resolve().parent
V3=BASE.parent
V2=V3.parent/"scale_v2_dev"
V1=V3.parent/"scale_v1"
GS=V2/"grounded_selector"
sys.path.insert(0,str(V1));sys.path.insert(0,str(GS))
from select_pairs import choose
from selector import BRANCHES, STATE_RULE, extract, select, state_link, payment_type

NEGATIVE=re.compile(r"^\s*Error(?:\s|:)",re.I)


def js(p):return json.loads(p.read_bytes())
def h(raw):return hashlib.sha256(raw).hexdigest()
def objhash(x):return h(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def filehash(p):return h(p.read_bytes())
def save(p,x):
    raw=(json.dumps(x,indent=2,ensure_ascii=False)+"\n").encode()
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError("Frozen file differs: "+p.name)
    else:p.write_bytes(raw)


def inputs():
    return [("v1",p) for p in sorted((V1/"tool/generation").glob("*.json"))]+[("v2",p) for p in sorted((V2/"materials/generation").glob("*.json"))]


def freeze():
    paths=inputs();old=js(GS/"design.lock.json")
    assert len(paths)==16 and {f.stem:filehash(f) for _,f in paths}==old["input_sha256"]
    assert old["implementation"]["extractor"]==filehash(GS/"selector.py")
    assert old["implementation"]["coverage_selector"]==filehash(V1/"select_pairs.py")
    assert old["implementation"]["coverage_implementation"]==filehash(V1.parents[1]/"lab/coding_method.py")
    save(BASE/"design.lock.json",{"rules":filehash(BASE/"protocol.json"),"compare":filehash(BASE/"compare.py"),
        "previous_design":filehash(GS/"design.lock.json"),"original_diagnostic":filehash(GS/"diagnostics.json"),"cohorts":{f.stem:c for c,f in paths},"original_packets":old["input_sha256"]})


def permitted_route(call,reply,previous_order,profiles):
    if not previous_order or call["tool"]!="return_delivered_order_items":return None
    order=previous_order["result"];got=reply["result"];args=call["arguments"]
    method=args.get("payment_method_id")
    if not method or got.get("return_payment_method_id")!=method:return None
    originals={p.get("payment_method_id") for p in order.get("payment_history",[]) if isinstance(p,dict) and p.get("transaction_type")=="payment" and p.get("payment_method_id")}
    if not originals:return None
    if method in originals:return {"route":"original","policy":"p069","evidence_events":[previous_order["id"],call["id"],reply["id"]],"instrument":method}
    profile=profiles.get(order.get("user_id"))
    if profile and payment_type(method)=="gift_card" and method in profile["result"].get("payment_methods",{}):
        return {"route":"alternate_existing_gift_card","policy":"p069","evidence_events":[profile["id"],previous_order["id"],call["id"],reply["id"]],"instrument":method}
    return None


def observe(t,policy):
    events=t["events"]; attempts=[]; orders={};profiles={}
    for i,e in enumerate(events):
        op=e.get("tool"); result=e.get("result")
        if e["role"]=="tool" and isinstance(result,dict) and i:
            before=events[i-1];args=before.get("arguments",{})
            if before.get("role")=="assistant" and before.get("tool")==op and isinstance(args,dict):
                if op=="get_user_details" and args.get("user_id") and result.get("user_id",args["user_id"])==args["user_id"]:
                    profiles[args["user_id"]]=e
                if op=="get_order_details" and result.get("order_id") and args.get("order_id")==result["order_id"]:
                    orders[result["order_id"]]=e
        if e["role"]!="assistant" or not op:continue
        args=e.get("arguments")
        if not isinstance(args,dict):continue
        prior=orders.get(args.get("order_id"))
        if op.startswith(("cancel_","modify_","exchange_","return_","update_")) and args.get("order_id"):
            orders.pop(args["order_id"],None)
        if op not in BRANCHES:continue
        kind=BRANCHES[op][0]
        obj=args.get(kind)
        if not isinstance(obj,str) or not obj:continue
        nxt=events[i+1] if i+1<len(events) else {}
        a=dict(op=op,object=obj,scope_policy=STATE_RULE[op],call=e["id"],receipt=None,outcome="unclassified",route=None)
        assert a["scope_policy"] in policy
        if nxt.get("role")=="tool" and nxt.get("tool")==op:
            a["receipt"]=nxt["id"]
            value=nxt.get("result")
            if state_link(op,args,value):
                a["outcome"]="positive_receipt"
                a["receipt_status"]=value["status"]
                a["route"]=permitted_route(e,nxt,prior,profiles)
            elif isinstance(value,str) and NEGATIVE.match(value):
                a["outcome"]="explicit_error"
                a["error_text_sha256"]=h(value.encode())
        attempts.append(a)
    return attempts


def category(rows,key,which):return [r for r in rows if r[key]==which]


def evaluate(task,pool,policy):
    st=time.process_time_ns()
    baseline=choose(task,pool)["coverage"]
    units={t["trajectory_id"]:extract(t,policy) for t in pool}
    grounded,decision,pairs=select(units,baseline)
    selection_ns=time.process_time_ns()-st
    attempts={t["trajectory_id"]:observe(t,policy) for t in pool}
    last={tid:{(a["op"],a["object"]):a for a in acts} for tid,acts in attempts.items()}
    strict=[];route_pairs=[];same=False;return_comparable=False;return_classifiable_pair=False
    for a,b in combinations(sorted(last),2):
        for op_obj in sorted(last[a].keys() & last[b].keys()):
            x,y=last[a][op_obj],last[b][op_obj];same=True
            if op_obj[0]=="return_delivered_order_items":return_comparable=True
            common={"traces":[a,b],"operation":op_obj[0],"object":op_obj[1],"calls":[x["call"],y["call"]],"receipts":[x["receipt"],y["receipt"]]}
            if {x["outcome"],y["outcome"]}=={"positive_receipt","explicit_error"}:
                strict.append(common|{"states":[x["outcome"],y["outcome"]]})
            if x["route"] and y["route"]:
                return_classifiable_pair=True
                if {x["route"]["route"],y["route"]["route"]}=={"original","alternate_existing_gift_card"}:
                    route_pairs.append(common|{"routes":[x["route"],y["route"]]})
    flat=[a for group in attempts.values() for a in group]
    summary={"support_count":len(pool),"pair_count":len(pairs),"units":sum(len(v) for v in units.values()),
        "traces_with_units":sum(bool(v) for v in units.values()),"any_units":any(units.values()),
        "any_two_sided_pair":any(p["two_sided"] for p in pairs),"any_aligned_distinct_facet_values":any(p["matched_distinct_observations"] for p in pairs),
        "grounded_differs_from_coverage":baseline!=grounded,"fallback":not baseline!=grounded,
        "any_modeled_write_attempt":bool(flat),"any_positive_receipt":any(a["outcome"]=="positive_receipt" for a in flat),
        "any_explicit_error_receipt":any(a["outcome"]=="explicit_error" for a in flat),
        "any_same_op_object_attempt_in_two_runs":same,
        "any_completed_vs_error_terminal_receipt":bool(strict),
        "any_observed_return_attempt":any(a["op"]=="return_delivered_order_items" for a in flat),
        "any_same_return_order_two_runs":return_comparable,"any_two_routes_classifiable_same_return_order":return_classifiable_pair,
        "any_permitted_route_identified":any(a["route"] for a in flat),
        "any_permitted_route_contrast":bool(route_pairs),
        "any_strict_receipt_or_route_branch_contrast":bool(strict or route_pairs)}
    return dict(summary=summary,coverage_pair=baseline,grounded_pair=grounded,decision=decision,units=units,
        all_pairs=pairs,observed_attempts=attempts,terminal_receipt_contrast_witnesses=strict,permitted_route_contrast_witnesses=route_pairs),selection_ns


def sum_group(tasks):
    valid=[t for t in tasks if t.get("expanded")]
    by_version={}
    for v in ["old","expanded"]:
        rows=[t[v]["summary"] for t in tasks if t.get(v)]
        by_version[v]={"tasks":len(rows),**{k:sum(x[k] for x in rows) for k in rows[0]}} if rows else {"tasks":0}
    comp={"paired_tasks":len(valid),"requested_tasks":len(tasks),"unavailable_expanded_tasks":len(tasks)-len(valid)}
    if valid:
        comp.update({k:sum(t["comparison"][k] for t in valid) for k in valid[0]["comparison"]})
    return {"by_pool":by_version,"comparison":comp}


def audit():
    freeze();locked=js(BASE/"design.lock.json")
    oldrows={r["task_id"]:r for r in js(GS/"diagnostics.json")["tasks"]}
    tasks=[];times=[]
    for cohort,src in inputs():
        tid=src.stem;old=js(src); policy={p["id"] for p in old["policy"]}
        olddata,ns=evaluate(tid,old["support_pool"],policy)
        prev=oldrows[tid]
        assert olddata["coverage_pair"]==prev["coverage_pair"] and olddata["grounded_pair"]==prev["selected_pair"] and prev["candidate_units"]==olddata["units"]
        t={"task_id":tid,"cohort":cohort,"domain":tid.split("-")[1],"old":olddata,"old_sha256":filehash(src)}
        ep=V3/"pools/generation"/(tid+".json")
        if not ep.is_file():
            t["expanded_status"]="unavailable";tasks.append(t);continue
        nd=js(ep)
        assert nd["task_id"]==tid and nd["policy"]==old["policy"] and nd["choose"]==2 and nd["objective"]==old["objective"]
        oo=old["support_pool"];nn=nd["support_pool"]
        assert nn[:len(oo)]==oo and len(oo)==4 and len(nn)>=4
        assert len({x["trajectory_id"] for x in nn})==len(nn)
        assert len({objhash(x["events"]) for x in nn})==len(nn)
        assert all(str(x["trajectory_id"]).startswith("S-") for x in nn)
        result,nx=evaluate(tid,nn,policy);t["expanded"]=result;t["expanded_sha256"]=filehash(ep)
        oldids={x["trajectory_id"] for x in oo}
        cov,ground=set(result["coverage_pair"]),set(result["grounded_pair"])
        oldcov,oldground=set(olddata["coverage_pair"]),set(olddata["grounded_pair"])
        t["support_trace_fingerprints"]={x["trajectory_id"]:objhash(x["events"]) for x in nn}
        t["comparison"]={"pool_grew":len(nn)>len(oo),"added_trajectories":len(nn)-len(oo),"expanded_grounded_vs_expanded_coverage":ground!=cov,
             "expanded_grounded_vs_original_grounded":ground!=oldground,"expanded_coverage_vs_original_coverage":cov!=oldcov,
             "expanded_grounded_vs_original_coverage":ground!=oldcov,"expanded_grounded_uses_new_trace":bool(ground-oldids),
             "expanded_coverage_uses_new_trace":bool(cov-oldids),"expanded_grounded_changed_only_among_old_traces":ground!=oldground and not(ground-oldids),
             "expanded_coverage_changed_only_among_old_traces":cov!=oldcov and not(cov-oldids),
             "expanded_grounded_retained_old_selected_trace_count":len(ground & oldground),"expanded_coverage_retained_old_selected_trace_count":len(cov & oldcov),
             "strict_contrast_newly_observed":result["summary"]["any_strict_receipt_or_route_branch_contrast"] and not olddata["summary"]["any_strict_receipt_or_route_branch_contrast"]}
        tasks.append(t);times.append({"task":tid,"old_selector_cpu_ns":ns,"expanded_selector_cpu_ns":nx,"old_bytes":src.stat().st_size,"new_bytes":ep.stat().st_size})
    groups={"all":sum_group(tasks)}
    for k,vals in [("domain",["airline","retail"]),("cohort",["v1","v2"])]:
        for f in vals:groups[f]=sum_group(category(tasks,k,f))
    save(BASE/"report.json",{"design_sha256":filehash(BASE/"design.lock.json"),"groups":groups,"tasks":tasks})
    if not (BASE/"cost.json").exists():save(BASE/"cost.json",{"per_task":times,"measurement":"one process_time_ns selection measurement; excludes the independent branch witness search and source loading. Model calls=0."})
    print(json.dumps(groups["all"],ensure_ascii=False))


if __name__=="__main__":
    if sys.argv[1:]==["freeze"]:freeze()
    elif sys.argv[1:]==["audit"]:audit()
    else:raise SystemExit("freeze or audit")
