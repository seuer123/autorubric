"""Freeze on ten v12 Q; independently replay the separately registered v13 Q."""
from pathlib import Path
from collections import Counter
import json
import sys
sys.dont_write_bytecode=True
from reader import HERE,V12,read_json,visible_rows,development_rows,h
from screen import screen

def dump(name,obj):
    (HERE/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
def method():
    return {k:h((HERE/k).read_bytes()) for k in ["screen.py","reader.py","run.py"]}
def apply(cache,rows):
    out=[]
    for r,ms in visible_rows(cache,rows):
        findings=screen(ms)
        out.append({"task":r["task"],"submission":r["submission"],"trial":r["trial"],"visible_sha256":r["visible_sha256"],
                    "natural_stop":r.get("natural_stop",True),"local_findings":findings,
                    "strict_R":"violated" if any(x["local"]=="contradiction" for x in findings) else "abstain"})
    return out
def fixed():
    p=HERE.parent/"state_development/structure.json"
    assert h(p.read_bytes())=="6aa8827a1ace2826604205743b26e7ded636a98f87490deb96d8d8702077eeae"
    rows=[{"task":g["id"],**{k:q[k] for k in ("role","submission","trial","source_member","source_member_sha256","visible_sha256","natural_stop")}}
             for g in read_json(p)["groups"] for q in g["shots"] if q["role"]=="Q"]
    assert len(rows)==48
    return rows
def main(mode,cache):
    if mode=="dev":
        rows=apply(cache,development_rows())
        dump("v12_natural.json",rows)
        dump("method.lock.json",{"files":method(),"development_projection":h((HERE/"v12_natural.json").read_bytes()),"development_queries":10})
    elif mode=="v13":
        assert read_json(HERE/"method.lock.json")["files"]==method()
        rows=apply(cache,fixed())
        dump("v13_results.json",rows)
    else:raise ValueError(mode)
    print(dict(Counter((r["natural_stop"],r["strict_R"],bool(r["local_findings"])) for r in rows)))
if __name__=="__main__":main(sys.argv[1],Path(sys.argv[2]))

