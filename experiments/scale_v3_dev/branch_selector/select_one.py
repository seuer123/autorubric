"""Apply the already frozen selector to one generation package; never reads a sibling or a Query."""
import argparse
import hashlib
import json
from pathlib import Path
from method import apply, BASE
from compare import GS

def select_support(path):
    if path.parent.name!="generation" or path.suffix!=".json":
        raise ValueError("Use a single file in the source's generation directory")
    raw=path.read_bytes();d=json.loads(raw)
    allowed={"task_id","domain","policy","endpoint_policy_sources","endpoints","objective","objective_source","choose","support_pool"}
    if set(d)!=allowed or d["task_id"]!=path.stem or d["choose"]!=2 or d["domain"] not in {"airline","retail"}:
        raise ValueError("Unrecognized Support packet")
    pool=d["support_pool"];ids={q["trajectory_id"] for q in pool}
    if len(pool)<3 or len(ids)!=len(pool) or not all(q.startswith("S-") for q in ids):
        raise ValueError("Candidate pool must have at least three unique Support IDs")
    version=json.loads((GS/"design.lock.json").read_bytes())["policy_text_sha256"][d["domain"]]
    policy={r["id"]:hashlib.sha256(r["text"].encode()).hexdigest() for r in d["policy"]}
    out=apply(d["task_id"],pool,d["domain"],set(policy),policy==version)
    evidence=next(p for p in out["pairs"] if p["ids"]==out["selected_pair"])
    return {"task_id":d["task_id"],"source_packet_sha256":hashlib.sha256(raw).hexdigest(),
        "coverage_pair":out["coverage_pair"],"selected_pair":out["selected_pair"],"decision":out["decision"],
        "selected_evidence":evidence,"design_sha256":hashlib.sha256((BASE/"design.lock.json").read_bytes()).hexdigest()}


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("generation_packet",type=Path);args=p.parse_args()
    print(json.dumps(select_support(args.generation_packet),ensure_ascii=False,indent=2))
