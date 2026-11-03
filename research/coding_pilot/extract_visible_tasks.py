#!/usr/bin/env python3
"""Read only allowlisted columns from pinned public Parquet; never load gold/test columns."""
import argparse, hashlib, io, json, sys, urllib.request
from pathlib import Path
try: import pyarrow.parquet as pq
except ImportError:
 sys.path.insert(0,"/tmp/autorubric_public_data_deps");import pyarrow.parquet as pq
ROOT=Path(__file__).resolve().parent
DATASET="princeton-nlp/SWE-bench_Verified";REVISION="c104f840cc67f8b6eec6f759ebc8b2693d585d4a"
URL=f"https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/data/test-00000-of-00001.parquet"
COLUMNS=["instance_id","repo","base_commit","problem_statement"]
def main():
 parser=argparse.ArgumentParser();parser.add_argument("--plan",default="selection_plan.json");args=parser.parse_args()
 b=urllib.request.urlopen(URL,timeout=90).read()
 # PyArrow column projection: excluded columns are not decoded or exposed to Python.
 tasks=pq.read_table(io.BytesIO(b),columns=COLUMNS).to_pylist()
 wanted={t["instance_id"] for t in json.loads((ROOT/args.plan).read_text())["tasks"]}
 selected=[t for t in tasks if t["instance_id"] in wanted]
 out=ROOT/"materials"/"tasks";out.mkdir(parents=True,exist_ok=True)
 records=[]
 for t in selected:
  data=(json.dumps(t,ensure_ascii=False,indent=2)+"\n").encode();p=out/(t["instance_id"]+".json");p.write_bytes(data)
  records.append({"instance_id":t["instance_id"],"repo":t["repo"],"base_commit":t["base_commit"],"problem_statement_utf8_bytes":len(t["problem_statement"].encode()),"path":str(p.relative_to(ROOT)),"sha256":hashlib.sha256(data).hexdigest()})
 manifest={"dataset":DATASET,"revision":REVISION,"source_url":URL,"source_sha256":hashlib.sha256(b).hexdigest(),"source_bytes":len(b),"columns_read":COLUMNS,"excluded_columns_not_decoded":["patch","test_patch","hints_text","FAIL_TO_PASS","PASS_TO_PASS","difficulty"],"source_parquet_saved":False,"tasks":records}
 (ROOT/("task_manifest_final.json" if "final" in args.plan else "task_manifest_v2.json" if "v2" in args.plan else "task_manifest.json")).write_text(json.dumps(manifest,indent=2)+"\n")
 print(json.dumps({"task_count":len(records),"columns_read":COLUMNS,"source_sha256":manifest["source_sha256"]}))
if __name__=="__main__":main()
