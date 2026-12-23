"""Find native order-budget or stock counterexamples in ORO's structurally excluded tasks."""

from collections import Counter
from decimal import Decimal
from hashlib import file_digest
import json
from pathlib import Path
import re

import duckdb

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1] / "scale_v15_dev/oro"
CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v15-oro")
AMOUNT = r"([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s*(?:PHP|pesos)\b"
CAP = re.compile(r"(?:up to|at most|at or under|no higher than|no more than|(?:can(?:not|['’]t)|must not) exceed|"
                 r"the spending limit is|my spending limit is|budget is(?: now)?|only got|(?:i(?:['’]ve)?\s+)?got|"
                 r"good for|only do)\s+" + AMOUNT, re.I)


def read(p):
    return json.loads(p.read_bytes())


def stable(p, info):
    raw = (json.dumps(info, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if not p.exists():
        p.write_bytes(raw)
    assert p.read_bytes() == raw


def sha(p):
    with p.open("rb") as opened:
        return file_digest(opened, "sha256").hexdigest()


def checked_constraints(steps):
    limits = []
    user_text = []
    orders = {}
    counts = Counter()
    for step in steps:
        event = step["step_id"]
        if step["source"] == "user":
            msg = step["message"] or ""
            user_text.append((event, msg))
            for m in CAP.finditer(msg):
                limits.append((event, Decimal(m[1].replace(",", "")), m[0]))
        for a in step["calls"] or []:
            if a["name"] == "place_test_order":
                orders[a["id"]] = (event, json.loads(a["arguments"]))
    matches = []
    for step in steps:
        for i, o in enumerate(step["receipts"] or [], 1):
            if o["id"] not in orders:
                continue
            call_step, call = orders[o["id"]]
            result = json.loads(o["body"])
            if not isinstance(result, dict) or result.get("status") != "placed":
                counts["non_placement_order_attempt"] += 1
                continue
            receipt = result["order"]
            assert (call["product_id"], call["sku"]) == (receipt["target"]["product_id"], receipt["target"]["sku"])
            limit = [x for x in limits if x[0] < call_step]
            must_stock = [(n, m) for n, m in user_text if n < call_step and re.search(r"\bin\s+stock\b", m, re.I)]
            stock_bad = receipt["in_stock_at_order"] is False and bool(must_stock)
            priced = receipt["currency"] == "PHP" and bool(limit)
            over = priced and Decimal(str(receipt["price_at_order"])) > limit[-1][1]
            counts["matched_placed_receipt"] += 1
            counts["budget_text_candidate"] += int(priced)
            counts["stock_expression_candidate"] += int(bool(must_stock))
            if over or stock_bad:
                later = [m for n, m in user_text if limit and limit[-1][0] < n < call_step]
                matches.append({"call_step": call_step, "receipt_step": step["step_id"], "receipt_in_step": i,
                                "sku": call["sku"], "actual_price": str(receipt["price_at_order"]), "in_stock": receipt["in_stock_at_order"],
                                "budget_match": list(map(str, limit[-1])) if limit else None,
                                "later_user_messages_require_review": later, "potential_over_budget": bool(over),
                                "potential_out_of_stock": stock_bad})
    return counts, matches


def main():
    role_path = SOURCE / "role_roster.json"
    roster = read(role_path)
    audit = read(SOURCE / "trace_inventory.json")
    eligible = {r["task"] for r in roster["tasks"]}
    scope = sorted({r["task"] for r in audit["rows"]} - eligible)
    assert len(scope) == 41 and not set(scope) & set(roster["reserve_ids"])
    source = next(r for r in read(SOURCE / "trace_manifest.json")["files"] if r["table"] == "trajectories")
    environment = CACHE / source["path"]
    assert sha(environment) == source["sha256"]

    with duckdb.connect() as db:
        data = db.execute("""
            SELECT task_id, episode_result_id, agent_id, list_transform(steps, step -> struct_pack(
                step_id := step.step_id, source := step.source, message := CASE WHEN step.source='user' THEN step.message END,
                calls := list_transform(list_filter(step.tool_calls, c -> c.function_name='place_test_order'),
                    c -> struct_pack(id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
                receipts := list_transform(step.observation_results, r -> struct_pack(id := r.source_call_id, body := r.content))
            ))
            FROM read_parquet(?) WHERE task_id IN (SELECT unnest(?))
            ORDER BY task_id, episode_result_id
        """, [str(environment), scope]).fetchall()
    assert len(data)==len({x[1] for x in data})==820 and {r[0] for r in data}==set(scope)
    totals = Counter()
    candidates = []
    for task, eid, agent, steps in data:
        counts, rows = checked_constraints(steps)
        totals.update(counts)
        candidates.extend({"task": task, "episode": eid, "agent": agent, **row} for row in rows)
    output = {"scope": "Exploratory error search restricted to 41 structurally excluded tasks for the 3-support + model-isolated Query design. No main reserve or model scoring input used and no hidden grader fields read. Regex matches are nominations only. Text coverage is incomplete and counts are not prevalence estimates.",
              "roster_sha256": sha(role_path), "source_sha256": source["sha256"], "episodes_scanned": len(data),
              "tasks_scanned": len(scope), "screen_counts": dict(totals), "candidates": candidates}
    stable(HERE / "candidates.json", output)
    print(dict(totals), "candidates", len(candidates), "source-positive candidate tasks", len({x["task"] for x in candidates}), flush=True)


if __name__ == "__main__":
    main()
