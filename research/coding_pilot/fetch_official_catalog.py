#!/usr/bin/env python3
"""Refresh metadata-only S3 trajectory index without fetching outcomes or bodies.
Defaults to a new file to preserve the frozen catalog used in selection.
"""
import argparse,concurrent.futures,hashlib,json,urllib.parse,urllib.request,xml.etree.ElementTree as ET
from pathlib import Path
ROOT=Path(__file__).resolve().parent
NS={"s":"http://s3.amazonaws.com/doc/2006-03-01/"}
def one(item):
 model=item["model_label"];run=item["source_run"];prefix=f"bash-only/{run}/trajs/";base="https://swe-bench-submissions.s3.amazonaws.com/?list-type=2&prefix="+urllib.parse.quote(prefix,safe="/")+"&max-keys=1000";url=base;rows=[];sources=[]
 while url:
  with urllib.request.urlopen(url,timeout=90) as r:b=r.read()
  root=ET.fromstring(b);sources.append({"url":url,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()})
  for c in root.findall("s:Contents",NS):
   key=c.findtext("s:Key",namespaces=NS)
   if key.endswith(".traj.json"):
    rows.append({"model":model,"source_run":run,"instance_id":key.split("/")[-2],"path":key,"native_bytes":int(c.findtext("s:Size",namespaces=NS)),"etag":c.findtext("s:ETag",namespaces=NS),"last_modified":c.findtext("s:LastModified",namespaces=NS),"native_source_url":"https://swe-bench-submissions.s3.amazonaws.com/"+key})
  token=root.findtext("s:NextContinuationToken",namespaces=NS);url=base+"&continuation-token="+urllib.parse.quote(token,safe="") if token else None
 return rows,sources
def main():
 ap=argparse.ArgumentParser();ap.add_argument("--output",default="official_catalog.refetched.json");a=ap.parse_args();models=json.loads((ROOT/"official_provenance.json").read_text())["models"];rows=[];sources=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
  for rr,ss in ex.map(one,models):rows+=rr;sources+=ss
 out=ROOT/a.output;out.write_text(json.dumps({"files":rows,"sources":sources,"scope":"metadata only; only trajs prefix listed"},indent=2)+"\n");print(json.dumps({"files":len(rows),"instances":len({x["instance_id"] for x in rows}),"output":str(out),"sha256":hashlib.sha256(out.read_bytes()).hexdigest()}))
if __name__=="__main__":main()
