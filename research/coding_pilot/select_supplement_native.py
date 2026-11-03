#!/usr/bin/env python3
"""Sequential outcome-blind selection with pre-frozen size rules.
No human/model sees content during selection; only exact structural sizes are used.
"""
import concurrent.futures,hashlib,json,urllib.request
from pathlib import Path
from acquire_native import events,blob
ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):p.write_bytes(blob(x))
def main():
 rules_path=ROOT/"selection_rules_supplement.json";rules=json.loads(rules_path.read_text())
 assert rules["frozen_before_supplement_candidate_bodies"]
 cat=json.loads((ROOT/"official_catalog.json").read_text());by={}
 for row in cat["files"]:by.setdefault(row["instance_id"],{})[row["model"]]=row
 models=rules["models"];support=models[:4];query=models[4:]
 eligible=[]
 for iid,m in by.items():
  if iid in rules["excluded_tasks"] or not all(mm in m for mm in models):continue
  if not (rules["metadata_support_native_bytes_min_exclusive"] < sum(m[mm]["native_bytes"] for mm in support) <= rules["metadata_support_native_bytes_max"]):continue
  if max(m[mm]["native_bytes"] for mm in query)>rules["metadata_each_query_native_bytes_max"]:continue
  eligible.append(iid)
 ordered=sorted(eligible,key=lambda x:sha((rules["seed"]+"\n"+x).encode()))[:rules["max_candidate_audits"]]
 base=json.loads((ROOT/"selection_plan_v2.json").read_text());accepted=list(base["tasks"]);audits=[];all_rows=list(base["trajectories"]);downloaded=0
 def get(row,role):
  nonlocal downloaded
  raw=ROOT/"raw"/"quarantine"/"official"/row["instance_id"]/(row["model"]+".traj.json");raw.parent.mkdir(parents=True,exist_ok=True)
  if raw.exists():b=raw.read_bytes()
  else:b=urllib.request.urlopen(row["native_source_url"],timeout=120).read();raw.write_bytes(b);downloaded+=len(b)
  assert len(b)==row["native_bytes"]
  j=json.loads(b);msgs=j.get("messages",[]);info=j.get("info",{});submission=info.get("submission","")
  ev,drop,unknown=events(msgs)
  visible={"instance_id":row["instance_id"],"model":row["model"],"representation":"all_visible_text_actions_observations_without_typed_reasoning_v2","events":ev,"final_patch":submission,"omission_accounting":drop,"unhandled_shapes":unknown};vb=blob(visible)
  # Keep candidate artifacts separate until the task is accepted; no content is emitted.
  dst=ROOT/"materials"/"budget_candidates"/role/row["instance_id"]/(row["model"]+".visible.json");dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(vb)
  return dict(row,role=role,raw_path=str(raw.relative_to(ROOT)),raw_sha256=sha(b),visible_path=str(dst.relative_to(ROOT)),visible_sha256=sha(vb),visible_utf8_bytes=len(vb),message_count=len(msgs),event_count=len(ev),typed_reasoning_blocks_excluded=drop["typed_reasoning"],unknown_shapes=unknown,has_submission_field="submission" in info,outcome_values_read=False)
 for iid in ordered:
  if downloaded>rules["max_new_download_bytes"]:raise RuntimeError("download budget exhausted")
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:s=list(ex.map(lambda m:get(by[iid][m],"support"),support))
  support_bytes=sum(x["visible_utf8_bytes"] for x in s);structural=all(not x["unknown_shapes"] and x["has_submission_field"] and x["event_count"]>0 for x in s)
  audit={"instance_id":iid,"candidate_rank":ordered.index(iid)+1,"support_visible_utf8_bytes":support_bytes,"support_structural":structural}
  if support_bytes>rules["support_visible_utf8_bytes_max"] or not structural:
   audit["accepted"]=False;audit["reason"]="support_size_or_structural";audits.append(audit);write(ROOT/"candidate_audits_supplement.json",audits);continue
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:q=list(ex.map(lambda m:get(by[iid][m],"query"),query))
  maxquery=max(x["visible_utf8_bytes"] for x in q);structural=all(not x["unknown_shapes"] and x["has_submission_field"] and x["event_count"]>0 for x in q)
  audit.update(query_visible_utf8_bytes_max=maxquery,query_structural=structural)
  okay=maxquery<=rules["each_query_visible_utf8_bytes_max"] and structural;audit["accepted"]=okay;audit["reason"]="passes_size_and_structure" if okay else "query_size_or_structural";audits.append(audit);write(ROOT/"candidate_audits_supplement.json",audits)
  if okay:
   index=len(accepted);split="dev" if index<4 else "test";accepted.append({"instance_id":iid,"split":split,"candidate_rank":ordered.index(iid)+1,"selection_hash":sha((rules["seed"]+"\n"+iid).encode()),"support_visible_utf8_bytes":support_bytes,"query_visible_utf8_bytes_max":maxquery})
   for row in s+q:
    src=ROOT/row["visible_path"];dst=ROOT/"materials"/row["role"]/iid/(row["model"]+".visible.json");dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(src.read_bytes());row.update(split=split,visible_path=str(dst.relative_to(ROOT)));all_rows.append(row)
   write(ROOT/"selection_plan_final.json",{"rules_sha256":sha(rules_path.read_bytes()),"rules":rules,"eligible_metadata_tasks":len(eligible),"tasks":accepted,"trajectories":all_rows,"candidate_audits_path":"candidate_audits_supplement.json","new_download_bytes":downloaded,"frozen_before_trajectory_content":True,"scope":"supplement rules frozen before new candidate bodies; existing 10 accepted tasks preserved; supplement rules frozen before new metadata candidates"})
   print(json.dumps({"accepted_count":len(accepted),"candidate_rank":ordered.index(iid)+1,"instance_id":iid,"support_visible_utf8_bytes":support_bytes,"query_visible_utf8_bytes_max":maxquery}),flush=True)
   if len(accepted)>=rules["target_task_count"]:break
 print(json.dumps({"final_accepted_count":len(accepted),"audited_candidates":len(audits),"metadata_eligible":len(eligible),"new_download_bytes":downloaded,"repositories":len({x["instance_id"].rsplit("-",1)[0] for x in accepted})}))
if __name__=="__main__":main()
