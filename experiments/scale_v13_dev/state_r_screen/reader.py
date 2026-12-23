"""Local-only reader for assigned fixed Query members. No Support decoded."""
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
HERE = Path(__file__).resolve().parent
V12 = HERE.parents[1] / "scale_v12_dev"
sys.dont_write_bytecode = True
sys.path.insert(0, str(V12 / "state_queue"))
import verify_visible as vv
from case_probe import named_sections

def h(data): return sha256(data).hexdigest()
def read_json(path): return json.loads(path.read_bytes())

def development_rows():
    chosen = [t for t in read_json(V12/"state_queue/structure.json")["groups"] if not t["structural_signals"]]
    assert [t["id"].split("-")[0] for t in chosen] == ["106","71","110","75","118"]
    return [{"task": t["id"], **{k:q[k] for k in ["role","submission","trial","source_member","source_member_sha256","visible_sha256"]}}
            for t in chosen for q in t["shots"] if q["role"]=="Q"]

def visible_rows(cache, rows):
    assert all(r["role"]=="Q" for r in rows)
    assert len({(r["submission"],r["source_member"]) for r in rows})==len(rows)
    sources=read_json(vv.SOURCE/"release_sources.json")["accessed_sources"]
    tool_bytes=(cache/"customer_tools.py.txt").read_bytes()
    assert h(tool_bytes)==sources["public_tools"]["sha256"]
    names={v.decode() for v in re.findall(rb'"name"\s*:\s*"([a-z_0-9]+)"',tool_bytes)}
    for issue in set(r["submission"] for r in rows):
        assert h((cache/f"submission-{issue}.zip").read_bytes())==vv.EXPECTED_ARCHIVES[issue]
    for r in rows:
        with ZipFile(cache/f"submission-{r['submission']}.zip") as z:
            raw=z.read(r["source_member"])
        assert h(raw)==r["source_member_sha256"]
        ix=named_sections(raw)
        def value(key):
            i,j=ix[key]
            return json.loads(raw[i:j])
        assert value("task_id")==r["task"] and value("evaluation_protocol_id")==vv.PROTOCOL
        turns=value("conversation")
        messages=[]
        for t in turns:
            if t.get("content")=="[TASK_DONE]": continue
            calls=[{k:c[k] for k in ("name","arguments","result")} for c in (t.get("tool_calls") or []) if c["name"] in names]
            content=t.get("content") or ""
            if calls or content: messages.append({"role":t["role"],"content":content,"tool_calls":calls})
        assert h(vv.canonical(messages))==r["visible_sha256"]
        yield r,messages

