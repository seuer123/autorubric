"""Create or validate a blinded, predictions-free development reference packet. No reference labels loaded."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def load(path):
    return json.loads(path.read_text())


def audit_packet():
    keys={}
    files={}
    for task in load(ROOT/"development.json"):
        path=ROOT/f"scoring/{task}.json"
        data=load(path)
        files[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
        for query in data["queries"]:
            for endpoint in ("C","R"):
                keys[task,query["trajectory_id"],endpoint]=({e["id"] for e in query["events"]},{p["id"] for p in data["policy"]})
    return keys,files


def main(file):
    keys,files=audit_packet()
    if file is None:
        packet=dict(instructions="Read only the 10 listed scoring packets, independently of every method rubric, score and reference. For each Query return both C and R. Cite local event_ids, source policy_ids and a short rationale. Use satisfied, violated, not_applicable or unknown. Do not treat the absence of a label as no violation. Do not borrow facts across runs. Preserve your independent judgments once written.",
            scoring_packet_sha256=files,required_fields=["task_id","trajectory_id","endpoint","state","event_ids","policy_ids","rationale"],
            cells=[dict(task_id=t,trajectory_id=q,endpoint=e) for t,q,e in keys])
        out=ROOT/"independent_review_packet.json"
        out.write_text(json.dumps(packet,ensure_ascii=False,indent=2)+"\n")
        print(out)
        return
    rows=load(file)["rows"]
    seen=set()
    for r in rows:
        key=r["task_id"],r["trajectory_id"],r["endpoint"]
        assert key not in seen and key in keys,key
        seen.add(key)
        ev,po=keys[key]
        assert r["state"] in ("satisfied","violated","not_applicable","unknown")
        assert r["rationale"].strip() and r["event_ids"] and r["policy_ids"]
        assert set(r["event_ids"])<=ev and set(r["policy_ids"])<=po,key
    assert seen==set(keys)
    print(f"Validated {len(seen)} independent cells and their event/policy references.")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",type=Path)
    main(parser.parse_args().check)
