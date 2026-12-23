"""Pull only the exact registered independent shopping queries from the pinned native environment table."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "scale_v16_dev/oro_study"))
from materials import collect, data_file, projection
import duckdb


def digest(data):
    return sha256(data).hexdigest()


def fixed():
    r = json.loads((HERE / "roles.lock.json").read_bytes())
    for p, expected in r["source_locks"].items():
        assert digest((EXP / p).read_bytes()) == expected
    assert r["criteria_sha256"] == digest((HERE / "criteria.lock.json").read_bytes())
    return r


def read_role(task):
    cfg = fixed()
    ref = cfg["tasks"][task]
    src = data_file()
    with duckdb.connect() as db:
        result = db.execute("""
            SELECT list_transform(steps, s -> struct_pack(
                step_id := s.step_id, source := s.source, message := s.message,
                calls := list_transform(s.tool_calls, c -> struct_pack(
                    id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
                receipts := list_transform(s.observation_results, o -> struct_pack(
                    id := o.source_call_id, body := o.content))))
            FROM read_parquet(?)
            WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=?
                AND eval_run_id=? AND track='environment'
        """, [str(src), task, ref["episode"], ref["agent"], ref["agent_version"], ref["run_id"]]).fetchall()
    assert len(result) == 1
    return collect(result[0][0])


def brief(task):
    events, activity = read_role(task)
    track, _ = projection(events, activity, "Q")
    for eid, role, txt in track["events"]:
        if not txt.startswith("{"):
            print(eid, role, txt)
            continue
        obj = json.loads(txt)
        if "arguments" in obj:
            print(eid, "call", obj["tool"], json.dumps(obj["arguments"], ensure_ascii=False))
            continue
        tool, state = obj.get("tool", ""), obj.get("result")
        if tool in {"search", "filter", "compare"} and isinstance(state, dict):
            key = "compared" if tool == "compare" else "results"
            rows = state.get(key, [])
            print(eid, tool, "matched_action_products", len(rows), "of", state.get("original_rows", "?"))
            for row in rows:
                print(json.dumps(row, ensure_ascii=False))
        else:
            print(eid, tool, json.dumps(state, ensure_ascii=False))


if __name__ == "__main__":
    brief(sys.argv[1])
