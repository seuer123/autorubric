#!/usr/bin/env python3
"""Retain process return codes separately from source-visible text (no test scores)."""
import argparse,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--plan",default="selection_plan_v2.json");a=ap.parse_args();p=ROOT/a.plan;plan=json.loads(p.read_text());rows=[]
 for row in plan["trajectories"]:
  b=(ROOT/row["raw_path"]).read_bytes();j=json.loads(b);obs=[]
  for i,m in enumerate(j["messages"]):
   extra=m.get("extra",{})
   if "returncode" in extra or extra.get("exception_info"):
    obs.append({"source_message":i,"returncode":extra.get("returncode"),"exception_info":extra.get("exception_info"),"exception_type":extra.get("exception_type")})
  rows.append({"instance_id":row["instance_id"],"source_run_label":row["model"],"role":row["role"],"split":row["split"],"source_raw_sha256":hashlib.sha256(b).hexdigest(),"observations":obs})
 suffix="final" if "final" in a.plan else "v2";out=ROOT/("selected_execution_metadata_"+suffix+".json");out.write_text(json.dumps({"plan_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"scope":"Separate process metadata, not part of frozen visible input-size screening. raw_output excluded; not a source of grading targets.","files":rows},ensure_ascii=False,indent=2)+"\n");print(json.dumps({"trajectories":len(rows),"metadata_path":str(out)}))
if __name__=="__main__":main()
