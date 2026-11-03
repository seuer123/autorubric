#!/usr/bin/env python3
"""Audit verbatim preservation using independent source-string checks, no labels."""
import argparse,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def text_parts(content):
 if isinstance(content,str):return [content]
 if isinstance(content,list):return [x["text"] for x in content if isinstance(x,dict) and x.get("type") in ("text","output_text","input_text") and isinstance(x.get("text"),str)]
 return []
def main():
 parser=argparse.ArgumentParser();parser.add_argument("--plan",default="selection_plan_v2.json");args=parser.parse_args()
 plan=json.loads((ROOT/args.plan).read_text());rows=[]
 for row in plan["trajectories"]:
  raw=(ROOT/row["raw_path"]).read_bytes();j=json.loads(raw);v=json.loads((ROOT/row["visible_path"]).read_text());ev=v["events"];groups={}
  for e in ev:groups.setdefault(e["source_message"],[]).append(e)
  issues=[];visible_parts=0;action_count=0;typed_reasoning=0
  if hashlib.sha256(raw).hexdigest()!=row["raw_sha256"]:issues.append({"problem":"raw_hash_mismatch"})
  if hashlib.sha256((ROOT/row["visible_path"]).read_bytes()).hexdigest()!=row["visible_sha256"]:issues.append({"problem":"visible_hash_mismatch"})
  for i,m in enumerate(j["messages"]):
   es=groups.get(i,[]);haystack="\n".join(e.get("text","") for e in es);role=m.get("role")
   if role in ("system","user","assistant","tool","exit"):
    for s in text_parts(m.get("content")):
     visible_parts+=1
     if s not in haystack:issues.append({"source_message":i,"problem":"visible_text_not_verbatim"})
    for c in m.get("tool_calls",[]):
     action_count+=1
     if not any(e.get("tool_call")==c for e in es):issues.append({"source_message":i,"problem":"tool_call_not_exact"})
   elif m.get("type")=="function_call_output":
    visible_parts+=1
    if not any(e.get("output")==m.get("output") for e in es):issues.append({"source_message":i,"problem":"tool_result_not_exact"})
   else:
    for item in m.get("output",[]):
     if item.get("type")=="message":
      for s in text_parts(item.get("content")):
       visible_parts+=1
       if s not in haystack:issues.append({"source_message":i,"problem":"provider_visible_text_not_verbatim"})
     elif item.get("type")=="function_call":
      action_count+=1
      if not any(e.get("arguments")==item.get("arguments") and e.get("call_id")==item.get("call_id") for e in es):issues.append({"source_message":i,"problem":"provider_action_not_exact"})
     elif item.get("type")=="reasoning":typed_reasoning+=1
  if v["final_patch"]!=j["info"].get("submission",""):issues.append({"problem":"final_patch_not_exact"})
  rows.append({"instance_id":row["instance_id"],"source_label":row["model"],"role":row["role"],"raw_sha256":hashlib.sha256(raw).hexdigest(),"visible_text_parts_checked":visible_parts,"exact_actions_checked":action_count,"typed_reasoning_blocks_excluded":typed_reasoning,"issues":issues})
 result={"tasks":len(plan["tasks"]),"trajectories":len(rows),"trajectories_with_issues":sum(bool(x["issues"]) for x in rows),"rows":rows,"scope":"Source-visible text and action argument conservation; not replay, semantic correctness or proof of upstream untruncated logs; no outcome fields accessed"}
 (ROOT/("visible_integrity_audit_final.json" if "final" in args.plan else "visible_integrity_audit.json")).write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n");print(json.dumps({k:v for k,v in result.items() if k!="rows"}))
if __name__=="__main__":main()
