#!/usr/bin/env python3
"""Fetch official native trajectories; audit structure without reading labels.
Material projection preserves full provider messages; a separate visible-message
projection omits only explicitly typed internal reasoning and provider wrappers.
No output string is truncated. Outcome fields are not accessed.
"""
import argparse,concurrent.futures,hashlib,json,re,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(x):return (json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n").encode()
def content_text(c):
 if isinstance(c,str):return c
 if isinstance(c,list):return "\n".join(x.get("text","") for x in c if isinstance(x,dict) and x.get("type") in ("text","output_text","input_text"))
 return json.dumps(c,ensure_ascii=False)
def events(messages):
 # Preserve every visible message text, action and tool result verbatim.
 # Drop only provider-typed internal reasoning, billing, usage and duplicate wrappers.
 out=[];dropped={"typed_reasoning":0};unknown=[]
 for i,m in enumerate(messages):
  role=m.get("role");typ=m.get("type")
  if role in ("system","user","tool","exit"):
   out.append({"source_message":i,"kind":role,"text":content_text(m.get("content",m.get("output","")))})
  elif role=="assistant":
   if m.get("content") is not None:
    out.append({"source_message":i,"kind":"assistant","text":content_text(m["content"])})
   for call in m.get("tool_calls",[]):out.append({"source_message":i,"kind":"action","tool_call":call})
  elif typ=="function_call_output":out.append({"source_message":i,"kind":"observation","call_id":m.get("call_id"),"output":m.get("output")})
  elif isinstance(m.get("output"),list):
   for j,item in enumerate(m["output"]):
    t=item.get("type")
    if t=="reasoning":dropped["typed_reasoning"]+=1
    elif t=="function_call":out.append({"source_message":i,"source_output":j,"kind":"action","name":item.get("name"),"call_id":item.get("call_id"),"arguments":item.get("arguments")})
    elif t=="message":out.append({"source_message":i,"source_output":j,"kind":"assistant","text":content_text(item.get("content",[]))})
    else:unknown.append({"source_message":i,"source_output":j,"type":t})
  else:unknown.append({"source_message":i,"role":role,"type":typ,"keys":sorted(m)})
 return out,dropped,unknown
def acquire(split):
 sizes=json.loads((ROOT/"official_size_audit.json").read_text());rows=[r for r in sizes["files"] if split=="all" or r["split"]==split]
 def f(row):
  raw=ROOT/"raw"/"quarantine"/"official"/row["instance_id"]/(row["model"]+".traj.json");raw.parent.mkdir(parents=True,exist_ok=True)
  if raw.exists():b=raw.read_bytes()
  else:b=urllib.request.urlopen(row["native_source_url"],timeout=120).read();raw.write_bytes(b)
  assert len(b)==row["native_bytes"]
  j=json.loads(b);msgs=j.get("messages",[]);info=j.get("info",{});submission=info.get("submission","")
  full={"instance_id":row["instance_id"],"model":row["model"],"trajectory_format":j.get("trajectory_format"),"native_messages":msgs,"final_patch":submission}
  path=ROOT/"materials"/row["role"]/row["instance_id"]/(row["model"]+".native.json");path.parent.mkdir(parents=True,exist_ok=True);fullb=blob(full);path.write_bytes(fullb)
  ev,drop,unknown=events(msgs);visible={"instance_id":row["instance_id"],"model":row["model"],"representation":"all_visible_text_actions_observations_without_typed_reasoning_v2","events":ev,"final_patch":submission,"omission_accounting":drop,"unhandled_shapes":unknown};visb=blob(visible);vp=path.with_suffix(".actions.json");vp.write_bytes(visb)
  counts={}
  for m in msgs:
   key=m.get("role",m.get("type","provider_response"));counts[key]=counts.get(key,0)+1
  return {k:row[k] for k in ("instance_id","model","role","split","native_source_url","source_run")}|{"raw_path":str(raw.relative_to(ROOT)),"raw_sha256":sha(b),"native_bytes":len(b),"native_material_bytes":len(fullb),"action_material_bytes":len(visb),"native_material_path":str(path.relative_to(ROOT)),"action_material_path":str(vp.relative_to(ROOT)),"native_material_sha256":sha(fullb),"action_material_sha256":sha(visb),"message_count":len(msgs),"message_shapes":counts,"event_count":len(ev),"omissions":drop,"unhandled_shapes":unknown,"submission_utf8_bytes":len(submission.encode()),"has_submission_field":"submission" in info,"outcomes_read":False}
 with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:results=list(ex.map(f,rows))
 oldpath=ROOT/"native_manifest.json";old=json.loads(oldpath.read_text())["files"] if oldpath.exists() else []
 newkeys={(x["instance_id"],x["model"]) for x in results};old=[x for x in old if (x["instance_id"],x["model"]) not in newkeys]
 oldpath.write_bytes(blob({"source":"official SWE-bench experiments S3","files":old+results,"outcomes_read":False,"no_strings_truncated":True}))
 stats=[]
 for iid in dict.fromkeys(x["instance_id"] for x in results):
  g=[x for x in results if x["instance_id"]==iid];s=[x for x in g if x["role"]=="support"];q=[x for x in g if x["role"]=="query"]
  stats.append({"instance_id":iid,"support_native_material_bytes":sum(x["native_material_bytes"] for x in s),"support_actions_material_bytes":sum(x["action_material_bytes"] for x in s),"max_query_actions_bytes":max((x["action_material_bytes"] for x in q),default=0),"unhandled_shapes":sum(len(x["unhandled_shapes"]) for x in g),"support_message_count":sum(x["message_count"] for x in s)})
 (ROOT/("native_size_summary_"+split+".json")).write_bytes(blob(stats));print(json.dumps(stats,indent=2))
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--split",choices=["dev","test","all"],default="dev");a=p.parse_args();acquire(a.split)
