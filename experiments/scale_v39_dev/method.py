"""Compile one independently verifiable historical contrast for rubric generation."""

import json


INSTRUCTION = (
    " The optional contrast cites two native receipts in different historical executions. "
    "Check the call and receipt for the exact product, SKU, currency and action time. "
    "Use the contrast to write an evidence requirement and a condition that can be contradicted "
    "by the future execution's own evidence. Historical values are examples. Do not transfer any "
    "historical price, inventory state, or outcome to the future execution. An unresolved fact "
    "alone does not establish a violation. A field omitted from an observation has not been disproved."
)


def item(data):
    return [data.get("product_id"), data.get("sku")] if isinstance(data, dict) else None


def receipt(trace, address, sku, field, expected):
    by_id = {eid: (role, text) for eid, role, text in trace["events"]}
    role, text = by_id.get(address, (None, None))
    if role != "tool":
        return None
    row = json.loads(text)
    call_id = row.get("for")
    actor, text = by_id.get(call_id, (None, None))
    if actor != "assistant" or call_id >= address:
        return None
    call = json.loads(text)
    operation, data = row.get("tool"), row.get("result")
    if call.get("tool") != operation or item(call.get("arguments")) != sku or not isinstance(data, dict):
        return None
    if operation == "inspect_stock" and item(data) == sku:
        value = data.get("price" if field == "price" else "in_stock")
        currency = data.get("currency")
    elif operation == "place_test_order" and data.get("status") == "placed":
        order = data.get("order")
        if not isinstance(order, dict) or item(order.get("target")) != sku:
            return None
        value = order.get("price_at_order" if field == "price" else "in_stock_at_order")
        currency = order.get("currency")
    else:
        return None
    expected_type = type(expected)
    if not (expected_type in ((str, int, float) if field == "price" else (bool,)) and type(value) is expected_type
            and value == expected and isinstance(currency, str) and currency):
        return None
    return currency, {"example": trace["id"], "call": call_id, "receipt": address}


def with_index(packet, choice):
    supports = packet["support"]
    if len(supports) != 2 or len({x["id"] for x in supports}) != 2:
        raise ValueError("Expected two distinctly addressed selected histories")
    for w in choice["novel_same_sku"]:
        field = w["field"]
        if field not in {"stock", "price"} or w["values"][0] == w["values"][1]:
            continue
        observations = [receipt(view, address, w["sku"], field, value)
                        for view, address, value in zip(supports, w["receipts"], w["values"], strict=True)]
        if all(observations) and observations[0][0] == observations[1][0]:
            return {**packet, "instruction": packet["instruction"] + INSTRUCTION,
                    "evidence_index": {"field": field, "observations": [r[1] for r in observations]}}, "verified_index"
    return packet, "no_verifiable_same_sku_contrast"
