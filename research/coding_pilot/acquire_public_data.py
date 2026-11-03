#!/usr/bin/env python3
"""Metadata-first public coding trajectory acquisition. Never prints grading fields.
Use `catalog`, then an explicitly frozen plan, then `acquire --plan ...`.
No model calls, no environment/config-file loading.
"""
import argparse, concurrent.futures, hashlib, json, re, time, urllib.request, urllib.parse
from pathlib import Path
ROOT=Path(__file__).resolve().parent
DATASET="tarsur385/swebench-verified-trajectories"
REVISION="773748a7c1222e8a642a7059821498e14293562a"
BASE=f"https://huggingface.co/api/datasets/{DATASET}/tree/{REVISION}"
MODELS=["claude-4.5-haiku-high","claude-4.5-opus-high","claude-opus-4.6","gemini-3-flash-high","gemini-3-pro","glm-5-high","gpt-5-mini","gpt-5.2-codex","gpt-5.2-high","minimax-m2.5-high"]
def sha(b): return hashlib.sha256(b).hexdigest()
def dump(path, obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")
def fetch(url):
 for attempt in range(4):
  try:
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"autorubric-public-data-audit/1.0"}),timeout=90) as r:
    return r.read(),r.headers.get("Link","")
  except Exception:
   if attempt==3: raise
   time.sleep(2**attempt)
def list_tree(model):
 url=BASE+"/swebench_verified_raw/"+model+"?recursive=true&expand=false&limit=1000"
 entries=[]; pages=[]
 while url:
  b,links=fetch(url); entries.extend(json.loads(b)); pages.append({"url":url,"sha256":sha(b),"bytes":len(b)})
  m=re.search(r'<([^>]+)>; rel="next"',links);url=m.group(1) if m else None
 return model,entries,pages
def catalog():
 all_files=[]; sources=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
  for model,entries,pages in ex.map(list_tree,MODELS):
   files=[dict(e,model=model,instance_id=e["path"].split("/")[-2]) for e in entries if e["type"]=="file" and e["path"].endswith(".traj.json")]
   all_files.extend(files);sources.extend(pages)
   print(json.dumps({"model":model,"file_count":len(files),"total_bytes":sum(e["size"] for e in files),"max_bytes":max((e["size"] for e in files),default=0)}),flush=True)
 dump(ROOT/"catalog.json",{"dataset":DATASET,"revision":REVISION,"card_license":"mit","files":all_files,"catalog_sources":sources})
 dump(ROOT/"catalog_summary.json",{"dataset":DATASET,"revision":REVISION,"model_count":len(MODELS),"files":len(all_files),"bytes":sum(e["size"] for e in all_files),"instances":len(set(e["instance_id"] for e in all_files)),"scope":"metadata only; no outcome fields or trajectory bodies read"})
def inspect_schema(path):
 """One excluded schema example; emit shape only, do not inspect values of result fields."""
 url=f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{path}"
 b,_=fetch(url);j=json.loads(b)
 msgs=j.get("messages",[]);info=j.get("info",{})
 report={"source_url":url,"sha256":sha(b),"bytes":len(b),"top_keys":sorted(j),"info_keys":sorted(info),"messages_count":len(msgs),"role_counts":{r:sum(x.get("role")==r for x in msgs) for r in set(x.get("role") for x in msgs)},"message_key_shapes":[list(t) for t in sorted(set(tuple(sorted(x)) for x in msgs))],"submission_type":type(info.get("submission")).__name__,"submission_chars":len(info.get("submission","")),"config_keys":sorted(info.get("config",{})),"excluded_from_final_tasks":True,"outcomes_read":False}
 dump(ROOT/"schema_audit.json",report);print(json.dumps(report))
def acquire(plan_path):
 plan=json.loads(Path(plan_path).read_text())
 if not plan.get("frozen_before_trajectory_content"): raise ValueError("Plan must be frozen before body acquisition")
 rows=plan["trajectories"]
 if len(set((r["model"],r["instance_id"]) for r in rows))!=len(rows):raise ValueError("duplicate rows")
 def get(row):
  path=row["path"];url=f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/{path}"
  b,_=fetch(url)
  if len(b)>plan["max_trajectory_bytes"]:raise ValueError("size threshold exceeded")
  # Raw data contains published outcomes. Quarantine raw bytes; never render them.
  raw=ROOT/"raw"/"quarantine"/row["role"]/row["instance_id"]/(row["model"]+".traj.json")
  raw.parent.mkdir(parents=True,exist_ok=True);raw.write_bytes(b)
  j=json.loads(b); msgs=j.get("messages",[]); info=j.get("info",{})
  submission=info.get("submission","")
  visible={"instance_id":row["instance_id"],"model":row["model"],"trajectory_format":j.get("trajectory_format"),"messages":msgs,"final_patch":submission}
  clean=ROOT/"materials"/row["role"]/row["instance_id"]/(row["model"]+".json");dump(clean,visible)
  checks={"valid_json":True,"has_system":any(m.get("role")=="system" for m in msgs),"has_user":any(m.get("role")=="user" for m in msgs),"has_assistant":any(m.get("role")=="assistant" for m in msgs),"has_observation":any(m.get("role") in ("tool","user") for m in msgs[2:]),"has_submission_field":"submission" in info and isinstance(submission,str),"messages_have_content":all("content" in m for m in msgs)}
  return dict(row,source_url=url,revision=REVISION,sha256=sha(b),bytes=len(b),raw_path=str(raw.relative_to(ROOT)),sanitized_path=str(clean.relative_to(ROOT)),sanitized_sha256=sha(clean.read_bytes()),message_count=len(msgs),role_counts={r:sum(m.get("role")==r for m in msgs) for r in set(m.get("role") for m in msgs)},checks=checks,outcome_fields_excluded=["resolved","scores","exit_status","model_stats"],outcome_values_read=False)
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex: results=list(ex.map(get,rows))
 dump(ROOT/"trajectory_manifest.json",{"dataset":DATASET,"revision":REVISION,"plan_sha256":sha(Path(plan_path).read_bytes()),"files":results,"total_bytes":sum(r["bytes"] for r in results),"notes":["No outcome-conditioned selection","Raw quarantine contains published result labels and must not be passed to generators or judges","Completeness checks are structural, not proof that upstream logs are untruncated","Task metadata must be joined from a separately allowlisted task file"]})
 print(json.dumps({"acquired":len(results),"bytes":sum(r["bytes"] for r in results),"structural_failures":sum(not all(r["checks"].values()) for r in results)}))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("command",choices=["catalog","schema","acquire"]);p.add_argument("--path");p.add_argument("--plan");a=p.parse_args()
 if a.command=="catalog":catalog()
 elif a.command=="schema":inspect_schema(a.path)
 else:raise SystemExit("HF mirror is not approved as native data after fidelity audit. Use select_budgeted_native.py / select_supplement_native.py.")
