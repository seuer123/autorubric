"""Read outcome-free ORO episode evidence through the preassigned development roles."""

from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SOURCE = EXP / "scale_v15_dev/oro"
CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v15-oro")
ACTION = {"add_to_cart", "inspect_stock", "remove_from_cart", "place_test_order"}
CATALOG = {"search": "results", "filter": "results", "compare": "compared"}


def read(path):
    return json.loads(path.read_bytes())


def data_file():
    manifest = read(SOURCE / "trace_manifest.json")
    chosen = next(r for r in manifest["files"] if r["table"] == "trajectories")
    path = CACHE / chosen["path"]
    with path.open("rb") as f:
        import hashlib
        assert hashlib.file_digest(f, "sha256").hexdigest() == chosen["sha256"]
    return path


def load_roles(phase, support_override=None):
    assert phase in ("support", "query")
    rosters = read(SOURCE / "role_roster.json")
    development = set(rosters["preassigned_development_tasks"])
    assert len(development) == 4 and not development & set(rosters["reserve_ids"])
    with duckdb.connect() as db:
        result = {}
        asset = str(data_file())
        for row in rosters["tasks"]:
            task = row["task"]
            if task not in development:
                continue
            role = (support_override or {}).get(task, row["support_pool"]) if phase == "support" else [row["held_out_query"]]
            assert len({r["models_observed"][0] for r in row["support_pool"] + [row["held_out_query"]]}) == 4
            tracks = {}
            for i, ref in enumerate(role, 1):
                steps, = db.execute("""
                    SELECT list_transform(steps, step -> struct_pack(
                        step_id := step.step_id, source := step.source, message := step.message,
                        calls := list_transform(step.tool_calls, c -> struct_pack(
                            id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
                        receipts := list_transform(step.observation_results, o -> struct_pack(
                            id := o.source_call_id, body := o.content))
                    ))
                    FROM read_parquet(?)
                    WHERE task_id=? AND episode_result_id=? AND agent_id=?
                          AND agent_version_id=? AND eval_run_id=? AND track='environment'
                """, [asset, task, ref["episode"], ref["agent"], ref["agent_version"], ref["run_id"]]).fetchone()
                tracks[f"S{i}" if phase == "support" else "Q1"] = (ref, steps)
            result[task] = tracks
    assert set(result) == development
    return result


def item(data):
    if not isinstance(data, dict):
        return None
    product, variant = data.get("product_id"), data.get("sku")
    return (product, variant) if isinstance(product, str) and isinstance(variant, str) else None


def parse(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return text


def collect(steps):
    events = []
    material = defaultdict(list)
    pending = {}
    by_id = {}
    for step in steps:
        number = step["step_id"]
        if step["message"]:
            role = "user" if step["source"] == "user" else "assistant"
            events.append((f"t{number:03}m", role, step["message"]))
        for i, call in enumerate(step["calls"] or [], 1):
            native = call["id"]
            assert native not in by_id and native
            address = f"t{number:03}a{i}"
            body = parse(call["arguments"])
            call = (address, call["name"], body)
            pending[native] = by_id[native] = call
            events.append((address, "assistant", {"tool": call[1], "arguments": body}))
        for i, receipt in enumerate(step["receipts"] or [], 1):
            address = f"t{number:03}o{i}"
            call_id, tool, args = pending.pop(receipt["id"])
            state = parse(receipt["body"])
            events.append((address, "tool", {"tool": tool, "for": call_id, "result": state}))
            if tool in ACTION and item(args) is not None:
                material[item(args)].append((address, tool, state))
    assert not pending
    assert len({eid for eid, _, _ in events}) == len(events)
    return events, material


def projection(events, activity, alias):
    relevant_products = {k[0] for k in activity}
    counts = defaultdict(int)
    rows = []
    for address, role, body in events:
        if role == "tool" and body["tool"] in CATALOG:
            tool = body["tool"]
            state = body["result"]
            group = CATALOG[tool]
            if isinstance(state, dict) and isinstance(state.get(group), list):
                candidates = state[group]
                assert all(isinstance(x, dict) for x in candidates)
                selected = [row for row in candidates if row.get("product_id") in relevant_products]
                lost = len(candidates) - len(selected)
                body = {**body, "result": {**state, group: selected, "scope": "Only products with cart, inspection or order actions in this trace are expanded.",
                                           "original_rows": len(candidates), "omitted_rows": lost}}
                counts[f"{tool}_omitted_rows"] += lost
                counts[f"{tool}_retained_rows"] += len(selected)
        text = json.dumps(body, ensure_ascii=False, separators=(",", ":")) if isinstance(body, dict) else body
        rows.append([address, role, text])
    return {"id": alias, "events": rows}, dict(counts)
