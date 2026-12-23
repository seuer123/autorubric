"""Q-only adapter for the last two immutable v56 registered task identities. No execution of archived text."""
from hashlib import sha1,sha256
import importlib.util
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[2]
V56=EXP/"scale_v56_dev"/"wildclaw_projection"
RES="fe5373aceb731e6a8632194b0ee0a6512c5f724779139898eb9b16a403b9dcf8"
PROJ="3b2be90e50cdf602d8819bdcd72bf3934ae2b649fe85493f85a06bc8117374ac"
TASKS=("01_Productivity_Flow_task_7_openmmlab_contributors","05_Creative_Synthesis_task_5_product_launch_video_to_json")
def sha(b):
    return sha256(b).hexdigest()
def read_pinned(path,digest):
    b=path.read_bytes();assert sha(b)==digest;return json.loads(b)
def role_specs():
    r=read_pinned(V56/"next_transfer_reservation.json",RES)
    assert tuple(v["task"] for v in r["roles"][-2:])==TASKS
    return r["source_revisions"],{v["task"]:v for v in r["roles"][-2:]}
def bound_bytes(url,blob,size):
    if size>1_000_000: raise ValueError("Outside the registered text/JSON size envelope")
    with urlopen(url,timeout=25) as r:b=r.read(size+1)
    assert len(b)==size and sha1(b"blob "+str(size).encode()+b"\0"+b).hexdigest()==blob
    return b
def projector():
    f=V56/"projector.py";assert sha(f.read_bytes())==PROJ
    s=importlib.util.spec_from_file_location("wire",f);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def normalize(raw):
    _,sep,lines=raw.partition(b'\n');assert sep
    ev=[]
    for line in lines.splitlines():
        o=json.loads(line)
        if o.get("type")!="message":continue
        m=o["message"];role=m.get("role")
        if role not in ("user","assistant","toolResult"):continue
        b=m["content"] if isinstance(m["content"],list) else [{"type":"text","text":m["content"]}]
        ev.append({"pos":len(ev)+1,"id":o["id"],"role":role,"text":"\n".join(x["text"] for x in b if x["type"]=="text"),
                   "calls":[{k:x[k] for k in ("id","name","arguments")} for x in b if role=="assistant" and x["type"]=="toolCall"],
                   "tool":m.get("toolName"),"link":m.get("toolCallId"),"is_error":m.get("isError")})
    return ev
def read_source(task):
    rev,rs=role_specs();assert task in TASKS
    row=rs[task];role=row["roles"]["Q1"];src=role["rfilename"]
    assert src==f"traces/{role['model']}/{task}.jsonl"
    raw=bound_bytes(f"https://huggingface.co/datasets/internlm/WildClawBench-Trajectories/resolve/{rev['traces']}/"+quote(src),role["source_git_blob"],role["source_bytes"])
    ev=normalize(raw)
    doc_path,blob,n=row["definition"]
    doc=bound_bytes(f"https://raw.githubusercontent.com/InternLM/WildClawBench/{rev['definitions']}/"+quote(doc_path),blob,n)
    published=doc.decode().split("## Prompt\n",1)[1].split("\n## Expected Behavior",1)[0].strip()
    users=[e for e in ev if e["role"]=="user"];assert len(users)==1
    delivered=re.sub(r'^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) \d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC\] ','',users[0]["text"],count=1)
    sep='Provide a complete, functional solution in a single pass with no placeholders. '
    actual=delivered.split(sep,1)[-1].strip()
    proj=projector();packet=proj.project(ev,120000)
    rowproof={"task":task,"query":"Q1","source_git_blob":role['source_git_blob'],"source_sha256":sha(raw),"source_bytes":len(raw),
              "definition_git_blob":blob,"definition_sha256":sha(doc),"archived_task_core_sha256":sha(actual.encode()),
              "published_task_core_sha256":sha(published.encode()),"exact_core_after_harness_prefix":actual==published,
              "recorded_user_sha256":sha(users[0]["text"].encode()),"source_event_count":len(ev),
              "mixed_packet_sha256":sha(proj.canonical(packet)),"mixed_packet_bytes":proj.wire_bytes(packet),"projection_stats":packet["stats"]}
    return actual,published,ev,packet,rowproof
def expected(task):
    rev,rs=role_specs();assert task in TASKS
    cat,stub=task.split("_task_",1)
    out={}
    for f in rs[task]["expected_files"]:
        rel=f["relative_path"];assert rel.startswith("gt/") and '..' not in rel and rel.endswith(('.json','.jsonl','.txt'))
        url=f"https://huggingface.co/datasets/internlm/WildClawBench/resolve/{rev['fixtures']}/workspace/{cat}/task_{stub}/"+quote(rel)
        out[rel]=bound_bytes(url,f["git_blob"],f["bytes"])
    return out
