"""Fetch only two registered Q bodies and their registered public definition/expected files."""
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from source_reader import HERE,TASKS,role_specs,sha,bound_bytes
from urllib.parse import quote
sys.path.insert(0,str(HERE.parent))
import shared
REG="6f473d5abdcad8271b91f69992c530368638c1230b738b9e642a317ce9e8bda5"
def acquire(scratch=None):
    assert sha((HERE.parent/"registration.lock.json").read_bytes())==REG
    rows=shared.registry()[3:];assert tuple(r["task"] for r in rows)==TASKS
    rev,_=role_specs()
    def one(r):
        t=r["task"]; source=r["roles"]["Q1"]
        record=shared.fetch(t,source);view=shared.projected_role(record,"query")
        packet=f"packets/{t}.json";shared.seal(HERE/packet,view)
        src,git,size=r["definition"]
        doc=bound_bytes("https://raw.githubusercontent.com/InternLM/WildClawBench/"+rev['definitions']+"/"+quote(src),git,size)
        published=doc.decode().split("## Prompt\n",1)[1].split("\n## Expected Behavior",1)[0].strip()
        users=[e["text"] for e in record["events"] if e["role"]=="user"];assert len(users)==1
        core=shared.CLOCK.sub("",users[0],count=1).split("Provide a complete, functional solution in a single pass with no placeholders. ",1)[-1].strip()
        refs={};witness={}
        for f in r["expected_files"]:
            assert f["relative_path"].startswith("gt/") and ".." not in f["relative_path"] and f["relative_path"].endswith((".json",".jsonl",".txt"))
            category,stub=t.split("_task_",1)
            url="https://huggingface.co/datasets/internlm/WildClawBench/resolve/"+rev["fixtures"]+"/workspace/"+category+"/task_"+stub+"/"+f["relative_path"]
            b=bound_bytes(url,f["git_blob"],f["bytes"])
            refs[f["relative_path"]]=b.decode()
            witness[f["relative_path"]]={"sha256":sha(b),"git_blob":f["git_blob"],"bytes":len(b)}
        if scratch is not None:
            scratch.mkdir(mode=0o700,parents=True,exist_ok=True)
            shared.seal(scratch/(t+'.json'),{"events":record["events"],"refs":refs,"published":published,"actual":core})
            (scratch/(t+'.json')).chmod(0o600)
        return {"task":t,"slot":"Q1","source_git_blob":record["git_blob"],"source_sha256":record["source_sha256"],"source_bytes":record["source_bytes"],
                **shared.user_binding(record["events"]),"packet":packet,"packet_sha256":shared.digest(HERE/packet),"wire_bytes":shared.wire_bytes(view),
                "public_event_count":len(record["events"]),"projected_stats":view["stats"],"definition_core_sha256":sha(published.encode()),
                "archived_core_sha256":sha(core.encode()),"exact_task_text_after_harness_wrapper":core==published,
                "definition_git_blob":git,"definition_sha256":sha(doc),"expected_files":witness}
    with ThreadPoolExecutor(2) as ex:manifest=list(ex.map(one,rows))
    shared.seal(HERE/"manifest.json",{"registration_sha256":REG,"rows":manifest})
    files=["manifest.json","acquire.py","source_reader.py"]+[m["packet"] for m in manifest]
    shared.seal(HERE/"material.lock.json",{"registration_sha256":REG,"files":{n:shared.digest(HERE/n) for n in files}})
if __name__=="__main__":
    acquire(Path(sys.argv[1]) if len(sys.argv)==2 else None)
