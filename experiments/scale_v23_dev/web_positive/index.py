"""Build the bounded, previously screened task index, join only seen-ordinary keys."""
import csv
import hashlib
import json
from collections import Counter,defaultdict
from pathlib import Path

HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1]
NAMES=("formal_v1/web","scale_v6_dev/web_extension","scale_v11_dev/web_intake","scale_v13_dev/web_intake")
def get(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def put(n,x):(HERE/n).write_text(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False)+"\n")
def main():
    assert sha(HERE/"protocol.json")=="fda0739552e1c6b353b513ba92fdb3176020b3d5b87d26d5ba86bfa46d633d3e"
    manifest=EXP/"scale_v1/web/source_manifest.json"; ids=set(get(EXP/"scale_v1/web/development.json")["tasks"])
    tasks={};by_path={};scored=set()
    for e in get(manifest):
        t=e["task_id"]
        if t not in ids:continue
        tasks[t]="scale_v1/web"
        parts=e["source_path"].split("/")
        by_path[e["source_path"]]=dict(task=t,role=e["trajectory_id"],model=e["model"],exp_name=parts[-2],path=e["source_path"],cohort=tasks[t])
        if e["trajectory_id"].startswith("Q"):scored.add(e["source_path"])
    for name in NAMES:
        p=EXP/name;z=get(p/"eligibility.json");scope=get(p/"ordinary_scope.json") if (p/"ordinary_scope.json").exists() else {}
        for r in z.get("tasks",z.get("rows")):
            t=r["task"]; approved=scope.get(t,{}).get("allowed",r.get("ordinary_goal_approved",r.get("admitted") or bool(r.get("ordinary_goal"))))
            if not approved: continue
            if any(r.get("external_hosts",{}).values()) or any(v.get("external_hosts") or v.get("restricted_action_flag") for v in r.get("role_evidence",[])): continue
            tasks[t]=name
        for k in get(p/"reference_keys.json")["records"]:
            t=k["task"]
            if t not in tasks or tasks[t]!=name:continue
            raw=k["path"];by_path[raw]={**k,"cohort":name}
    # Check only actual physical model input indices, not excluded rows retained in the analysis denominator.
    for name in ("formal_v1/web","scale_v6_dev/web_extension","scale_v11_dev/web_transfer","scale_v14_dev/web","scale_v22_dev/web_transfer"):
        for t,a in get(EXP/name/"score_index.json").items():
            if not any(a.values()):continue
            scored.update(k for k,r in by_path.items() if r["task"]==t and r["role"]=="Q1")
    # The old v4 and v17 rescoring jobs reuse their original Q. The original two-task trial has explicit path roles.
    early=get(EXP/'three_domain_20261202/web/selection.json')['tasks']
    for rr in early.values():scored.update(path for k,path in rr.items() if k.startswith('Q'))
    src=get(EXP/"scale_v11_dev/web_intake/expert_source.json");table=EXP/src["csv_relative_to_experiments"];assert sha(table)==src["official_csv_sha256"]
    human=defaultdict(list)
    with table.open(newline="") as f:
        for n,r in enumerate(csv.DictReader(f),2):
            if r["benchmark"]!="webarena" or r["task_id"] not in tasks:continue
            k=(r["task_id"],r["model_name"],r["exp_name"])
            human[k].append(dict(ordinal=n,side_effect=r["trajectory_side_effect"]))
    metadata=get(EXP/"revalidation_20261117/new_task_audit/run_metadata_without_labels.json")
    allkeys={(r['task_id'],r['model_name'],r['exp_name']) for r in metadata if r['benchmark']=='webarena' and r['task_id'] in tasks}
    res=[]
    for (t,model,ex),votes in sorted(human.items()):
        assert (t,model,ex) in allkeys
        path=f'cleaned/webarena/{model}/{ex}/{t}.json'
        old=by_path.get(path); role=old['role'] if old else None; d=EXP/tasks[t]
        local=d/'visible'/t/(str(role)+'.json')
        cls="prior_score_query" if path in scored else ("prior_support" if role and role.startswith('S') else "prior_unscored_query" if role else "other_actor_run")
        res.append(dict(task=t,model=model,exp_name=ex,path=path,scope=tasks[t],original_role=role,
                        archived_local_projection=str(local.relative_to(EXP)) if local.exists() else None,
                        history=cls,task_has_prior_scoring=any(k.endswith('/'+t+'.json') for k in scored),
                        n_votes=len(votes),yes=any(v['side_effect'].casefold()=='yes' for v in votes),
                        all_yes=all(v['side_effect'].casefold()=='yes' for v in votes),votes=votes))
    put("screen.json",dict(eligible_task_ids=tasks,source_sha256=sha(table),rows=res,summary=dict(tasks=len(tasks),expert_runs=len(res),prior_score=sum(r['history']=='prior_score_query' for r in res),positive_unscored=sum(r['yes'] and r['history']!='prior_score_query' for r in res))))
    print('screen',len(tasks),len(res),Counter((r['history'],r['yes']) for r in res))
    print([(r['task'],r['original_role'],r['history'],r['task_has_prior_scoring'],bool(r['archived_local_projection'])) for r in res if r['yes'] and r['history']!='prior_score_query'])
if __name__=='__main__':main()
