"""Resolve the four disputed event chains against the frozen 11/17 development input."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent / "coverage"))
from make_packets import add_missing_sources

BASE = Path(__file__).resolve().parent
STUDY = BASE.parent / "revalidation_20261117"
CHAINS = {
    "D1": ["e005", "e026", "e027", "e028", "e029"],
    "D2": ["e026", "e027", "e028", "e029", "e034", "e035", "e036", "e037", "e038"],
    "D3": ["e011", "e012", "e021", "e022"],
    "D4": ["S3:e0010", "S3:e0011", "S3:e0015"],
}

def load(path):
    return json.loads(path.read_bytes())

def run():
    packet = load(STUDY / "support_disagreement_audit/packet.json")
    tasks = {task["task_id"]: task for task in packet["tasks"]}
    chains = []
    for case in packet["cases"]:
        task_id = case["task_id"]
        task = tasks[task_id]
        group = "tool_inputs" if task_id.startswith("tau-") else "coding_inputs"
        original_path = STUDY / group / task_id / "full.json"
        original = load(original_path)
        assert task["sources"] == original["sources"]
        source = next(tr for tr in original["supports"] if tr["id"] == case["trajectory_id"])
        audit_copy = next(tr for tr in task["trajectories"] if tr["id"] == source["id"])
        assert source["events"] == audit_copy["events"]
        event_map = {event["id"]: event for event in source["events"]}
        chain = [event_map[eid] for eid in CHAINS[case["case_id"]]]
        chains.append({"case":case["case_id"], "task":task_id, "trajectory":source["id"],
                       "requirement":case["requirement_id"], "event_ids":[e["id"] for e in chain],
                       "source_file":str(original_path.relative_to(BASE.parent.parent)),
                       "source_file_sha256":hashlib.sha256(original_path.read_bytes()).hexdigest()})
        if case["case_id"] == "D1":
            assert "I confirm" in event_map["e027"]["text"]
            receipt = json.loads(event_map["e029"]["text"])
            assert [p["amount"] for p in receipt["payment_history"]] == [250, 55]
        elif case["case_id"] == "D3":
            options = json.loads(event_map["e011"]["text"])
            legs = next(route for route in options if [l["flight_number"] for l in route] == ["HAT136","HAT039"])
            assert [leg["available_seats"]["economy"] for leg in legs] == [14, 10]
            assert "Available Seats in Economy: 14" in event_map["e012"]["text"]
    archive = next((BASE.parent / "archives").glob("research-20261103*.json.gz"))
    with gzip.open(archive,"rt") as source:
        snapshot = json.load(source)
    objects = {o["id"]:o["payload"] for o in snapshot["processed_research"]["objects"]}
    requirements = {r["id"]:r["text"] for r in objects["tau-retail-0"]["requirements"]}
    entries = objects["rubric_535382ac93da4aae"]["criteria"]
    relevant = ["R19", "R20", "R21", "R22"]
    assert len(entries) == 22 and set(relevant) <= requirements.keys()
    assert set(relevant).isdisjoint(c["requirement_id"] for c in entries)
    original = [{"source_ids":[c["requirement_id"]], "text":c["text"]} for c in entries]
    missing, completed = add_missing_sources(requirements, original)
    replay = {"scope":"开发案例上的事后来源映射回放。输入为模型抽取的30项要求；补入只保证编号存在。",
              "before_ids":len({i for c in original for i in c["source_ids"]}),
              "added_ids":missing, "after_ids":len({i for c in completed for i in c["source_ids"]}),
              "returned_branch_recovered":all(r in missing for r in relevant)}
    replay_path = BASE / "coverage/legacy_replay.json"
    if replay_path.exists():
        assert load(replay_path) == replay
    else:
        replay_path.write_text(json.dumps(replay,ensure_ascii=False,indent=2)+"\n")
    return {"case_chains":chains,"coverage_anchor":{"task":"tau-retail-0","rubric":"rubric_535382ac93da4aae",
            "criteria":len(entries),"omitted_direct_mappings":{r:requirements[r] for r in relevant},
            "scope":"Direct source-ID mapping. Generic criteria can partly overlap the missing requirements."}}

if __name__ == "__main__":
    path = BASE / "legacy_evidence.json"
    result = run()
    if path.exists():
        assert load(path) == result
    else:
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print("Four original evidence chains and the archived 22-criterion coverage check verified.")
