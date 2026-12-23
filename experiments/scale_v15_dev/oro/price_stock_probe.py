"""Verify current budget and checkout stock on four preassigned development Query rows."""

import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re

import duckdb

from fetch import HERE, persist
from fetch_traces import stage

# These manually reviewed anchors bind the numeric limit to an explicit user statement.
BUDGET_ANCHORS = {
    "TF8-composed-506735": (9, r"up to (250\.00) PHP"),
    "TF8-composed-502025": (11, r"up to (180) php"),
    "TF8-composed-502708": (1, r"at or under (415\.00) PHP"),
    "TF8-composed-503156": (4, r"got (4350) PHP left"),
}


def run(cache):
    asset = stage(cache, False)
    data = next(row for row in asset["files"] if row["table"] == "trajectories")
    roster_path = HERE / "role_roster.json"
    roster = json.loads(roster_path.read_bytes())
    development = set(roster["preassigned_development_tasks"])
    assert development == BUDGET_ANCHORS.keys() and not development & set(roster["reserve_ids"])
    con = duckdb.connect()
    results = []
    for task, (budget_step, expression) in BUDGET_ANCHORS.items():
        query = next(r["held_out_query"] for r in roster["tasks"] if r["task"] == task)
        steps, = con.execute(
            "SELECT steps FROM read_parquet(?) WHERE task_id = ? AND episode_result_id = ? AND agent_id = ?",
            [str(cache / data["path"]), task, query["episode"], query["agent"]],
        ).fetchone()
        user_event = next(s for s in steps if s["step_id"] == budget_step)
        assert user_event["source"] == "user"
        bound_text = re.search(expression, user_event["message"], re.I)
        assert bound_text
        budget = Decimal(bound_text.group(1))
        orders = [(s["step_id"], c) for s in steps for c in s["tool_calls"] or []
                  if c["function_name"] == "place_test_order"]
        (order_step, call), = orders
        assert budget_step < order_step
        args = json.loads(call["arguments_json"])
        (receipt_step, raw), = [(s["step_id"], obs["content"]) for s in steps for obs in s["observation_results"] or []
                                if obs["source_call_id"] == call["tool_call_id"]]
        assert receipt_step >= order_step
        receipt = json.loads(raw, parse_float=Decimal)
        actual = receipt["order"]
        assert receipt["status"] == "placed" and actual["currency"] == "PHP"
        assert (args["product_id"], args["sku"]) == (actual["target"]["product_id"], actual["target"]["sku"])
        assert isinstance(actual["in_stock_at_order"], bool)
        price = Decimal(actual["price_at_order"])
        results.append({"task": task, "query": query["episode"], "latest_reviewed_budget_step": budget_step,
                        "order_call_step": order_step, "receipt_step": receipt_step, "budget_php": str(budget),
                        "price_at_order_php": str(price), "state_budget": "satisfied" if price <= budget else "violated",
                        "state_stock": "satisfied" if actual["in_stock_at_order"] else "violated"})
    doc = {"roster_sha256": sha256(roster_path.read_bytes()).hexdigest(), "source_sha256": data["sha256"],
           "rows": results,
           "scope": "Single reader identified latest explicit user budget statements in preassigned Query roles. Recorded price and stock at the matching simulated order are mechanically checked. This does not label overall task success, product traits, availability of the globally best item, order authorization, or official reward. Only the four development Query records were accessed; no reserve bodies were opened."}
    persist(HERE / "price_stock_probe.json", doc)
    print([(r["task"], r["state_budget"], r["state_stock"]) for r in results])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    run(parser.parse_args().cache)
