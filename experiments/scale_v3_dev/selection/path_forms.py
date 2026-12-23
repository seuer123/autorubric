"""Descriptive terminal-path morphology after primary findings; no effect or compliance conclusion."""
import sys
from pathlib import Path
from compare import BASE,V3,inputs,js,save,filehash

WRITE_PREFIX=("book_","cancel_","update_","modify_","return_","exchange_","send_certificate")
def policy_id(t):return "p015" if "-airline-" in t else "p017"


def freeze():
    save(BASE/"path_forms.lock.json",{"posthoc":True,"code_sha256":filehash(Path(__file__)),"primary_sha256":filehash(BASE/"report.json"),
        "registered_before_supplemental_computation":"Compare (A) a previously verified concrete successful write/request-state receipt and (B) a separate execution of same archived task ending in transfer_to_human_agents with adjacent exact successful receipt and no business write attempt anywhere (including book/update/certificate). Both are artifacts of actual transactions; task-level, not same object and not a normative or successful resolution assertion. No selection change, no other new definitions."})


def run():
    freeze()
    recs={r["task_id"]:r for r in js(BASE/"report.json")["tasks"]}
    result=[];counts={}
    for cohort,path in inputs():
        tid=path.stem
        for version in ("old","expanded"):
            packet=path if version=="old" else V3/"pools/generation"/path.name
            if not packet.is_file():continue
            data=js(packet); audit=recs[tid][version];who=[];what=[]
            assert policy_id(tid) in {p["id"] for p in data["policy"]}
            for tr in data["support_pool"]:
                k=tr["trajectory_id"];ev=tr["events"]
                for a in audit["observed_attempts"][k]:
                    if a["outcome"]=="positive_receipt":what.append({"trajectory_id":k,"operation":a["op"],"object":a["object"],"event_ids":[a["call"],a["receipt"]],"policy_id":a["scope_policy"]})
                if len(ev)<2:continue
                e,r=ev[-2:]
                if (any(a["role"]=="assistant" and a.get("tool","").startswith(WRITE_PREFIX) for a in ev) or
                    e.get("role")!="assistant" or e.get("tool")!="transfer_to_human_agents" or
                    r.get("role")!="tool" or r.get("tool")!=e["tool"] or r.get("result")!="Transfer successful"):continue
                who.append({"trajectory_id":k,"policy_id":policy_id(tid),"event_ids":[e["id"],r["id"]]})
            w={v["trajectory_id"] for v in what};t={v["trajectory_id"] for v in who};assert w.isdisjoint(t)
            result.append({"task_id":tid,"cohort":cohort,"version":version,"verified_typed_write_receipts":what,"write_free_successful_terminal_handoffs":who,"distinct_paths":bool(w and t)})
    for version in ["old","expanded"]:
        z=[r for r in result if r["version"]==version]
        counts[version]={"n_tasks":len(z),"any_confirmed_write":sum(bool(r["verified_typed_write_receipts"]) for r in z),"any_pure_handoff":sum(bool(r["write_free_successful_terminal_handoffs"]) for r in z),"both_observed_on_separate_support_runs":sum(r["distinct_paths"] for r in z),"task_ids_with_both":[r["task_id"] for r in z if r["distinct_paths"]]}
    save(BASE/"path_forms.json",{"protocol_sha256":filehash(BASE/"path_forms.lock.json"),"summary":counts,"rows":result})
    print(counts)
if __name__=="__main__":
    if sys.argv[1:]==["freeze"]:freeze()
    elif sys.argv[1:]==["audit"]:run()
    else:raise SystemExit("freeze or audit")
