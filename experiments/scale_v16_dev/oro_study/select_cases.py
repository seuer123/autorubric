"""Select two Support trajectories by material evidence contrast or exhaustive coverage."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations
from random import Random
import re

from materials import item


@dataclass
class Evidence:
    coverage: set
    factors: set
    item_states: dict


def states_for(key, records):
    values = []
    market = []
    for address, op, body in records:
        if not isinstance(body, dict):
            continue
        effect = None
        if op == "inspect_stock" and item(body) == key:
            effect = (body.get("currency"), body.get("price"), body.get("in_stock"))
        elif op == "place_test_order" and body.get("status") == "placed":
            order = body.get("order") or {}
            if item(order.get("target")) == key:
                effect = (order.get("currency"), order.get("price_at_order"), order.get("in_stock_at_order"))
        elif op == "add_to_cart":
            change = body.get("market_event") or {}
            if item(change.get("target")) == key:
                market.append((address, change))
        if effect is not None and isinstance(effect[2], bool) and effect[0]:
            values.append((address, op, effect))
    return values, market


def describe(events, activity):
    coverage = set()
    factors = set()
    states = {}
    operation_sequence = []
    for _, role, body in events:
        if role == "assistant" and isinstance(body, dict):
            op = body["tool"]
            coverage.add("tool:" + op)
            operation_sequence.append(op)
        elif role == "user":
            if re.search(r"\b(?:now|balance|still|re.check|cheaper|expensive)\b", body, re.I):
                coverage.add("shopper:recent_update")
        elif role == "tool":
            tool = body["tool"]
            result = body["result"]
            if isinstance(result, dict):
                for marker in ("status", "market_event", "in_stock", "sent"):
                    if marker in result:
                        value = result[marker]
                        label = value if isinstance(value, (str, bool)) else "present"
                        coverage.add(f"observation:{tool}:{marker}:{label}")
                if "returned" in result:
                    coverage.add(f"catalog:{tool}:" + ("nonempty" if result["returned"] else "empty"))
    coverage.update(f"transition:{a}>{b}" for a, b in zip(operation_sequence, operation_sequence[1:]) if a != b)
    active_orders = set()
    for sku, records in activity.items():
        for _, tool, receipt in records:
            if tool == "place_test_order" and isinstance(receipt, dict) and receipt.get("status") == "placed":
                if item((receipt.get("order") or {}).get("target")) == sku:
                    active_orders.add(sku)
    for sku, records in activity.items():
        found, market = states_for(sku, records)
        if found:
            states[sku] = found
        if len(found) >= 2 and found[-1][1] == "place_test_order":
            factors.add("same_sku_read_and_order")
            coverage.add("linked:inspection_to_order")
        for change_address, change in market:
            kind = change.get("kind")
            if kind not in ("stockout", "price_change"):
                continue
            if any(address[:4] > change_address[:4] for address, _, _ in found):
                factors.add("read_after_" + kind)
            if active_orders:
                factors.add(("ordered_changed_sku_" if sku in active_orders else "ordered_different_sku_") + kind)
            coverage.add("market:" + kind)
    return Evidence(coverage, factors, states)


def compare(left, right):
    witnesses = []
    for sku in sorted(left.item_states.keys() & right.item_states.keys()):
        first = left.item_states[sku]
        second = right.item_states[sku]
        for col, facet in ((1, "price"), (2, "stock")):
            for a in first:
                for b in second:
                    av, bv = a[2][col], b[2][col]
                    if a[2][0] != b[2][0] or av is None or bv is None or av == bv:
                        continue
                    if bv in {r[2][col] for r in first} or av in {r[2][col] for r in second}:
                        continue
                    witnesses.append({"sku": list(sku), "field": facet, "receipts": [a[0], b[0]], "values": [av, bv]})
                    break
                else:
                    continue
                break
    return witnesses


def choose(task, all_evidence, identities=None):
    options = []
    for pair in combinations(sorted(all_evidence), 2):
        if identities:
            l, r = (identities[k] for k in pair)
            if l["agent"] == r["agent"] or set(l["models_observed"]) & set(r["models_observed"]):
                continue
        a, b = (all_evidence[k] for k in pair)
        contrast = compare(a, b)
        one_side_factors = [sorted(a.factors - b.factors), sorted(b.factors - a.factors)]
        rank = (len(contrast), min(map(len, one_side_factors)), len(a.coverage | b.coverage))
        options.append({"pair": list(pair), "rank": list(rank), "novel_same_sku": contrast,
                        "one_side_factors": one_side_factors, "union_coverage": sorted(a.coverage | b.coverage)})
    assert len(options) > 1
    cov = max(options, key=lambda x: x["rank"][-1])
    evid = max(options, key=lambda x: x["rank"])
    if evid["rank"][:2] <= cov["rank"][:2]:
        evid = cov
    seed = int(sha256(("oro-v16:" + task).encode()).hexdigest()[:8], 16)
    random = Random(seed).choice(options)
    return {"pairs": options, "random": random, "coverage": cov, "evidence": evid,
            "changed": cov["pair"] != evid["pair"]}
