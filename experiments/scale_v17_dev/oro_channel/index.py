"""Annotate channels and native pointer relations in an immutable ORO packet."""

import json


def parse(text):
    try:
        obj = json.loads(text)
    except (TypeError, ValueError):
        return {}
    if isinstance(obj, dict) and isinstance(obj.get("tool"), str):
        return obj
    return {}


def evidence_index(events):
    """Index metadata only. No verdict, proposed answer, extracted statement, or reference."""
    assert len({r[0] for r in events}) == len(events)
    calls, replies = {}, {}
    spoken_user = []
    agent_text = {}
    for event, role, text in events:
        body = parse(text)
        if role == "user":
            spoken_user.append(event)
        elif role == "assistant":
            if "arguments" in body:
                calls[event] = body
            else:
                agent_text[event] = text
        elif role == "tool":
            parent = body["for"]
            assert parent in calls and parent not in replies
            assert body["tool"] == calls[parent]["tool"]
            replies[parent] = (event, body["result"])
        else:
            raise ValueError(f"Unexpected role {role}")
    assert set(calls) == set(replies)

    delivered = []
    confirmed_wrappers = set()
    other_calls = []
    for call, payload in calls.items():
        receipt, state = replies[call]
        if payload["tool"] != "message" or not isinstance(state, dict) or state.get("sent") is not True:
            other_calls.append(call)
            continue
        content = payload["arguments"].get("content")
        assert isinstance(content, str) and content.strip()
        wrappers = [ev for ev, text in agent_text.items()
                    if ev[:4] == call[:4] and text.strip() == content.strip()]
        confirmed_wrappers.update(wrappers)
        delivered.append([call, receipt, wrappers])

    catalog = []
    checkout = []
    for call, payload in calls.items():
        receipt, state = replies[call]
        if not isinstance(state, dict):
            continue
        tool = payload["tool"]
        if tool == "compare":
            for row in state.get("compared", []):
                fields = list(sorted(row.get("facts", {})))
                exact_variants = [v.get("sku") for v in row.get("variants", []) if v.get("sku")]
                catalog.append([receipt, row.get("product_id"), exact_variants, fields])
        elif tool in ("inspect_stock", "add_to_cart", "place_test_order", "remove_from_cart"):
            args = payload["arguments"]
            identity = [args.get("product_id"), args.get("sku")]
            if all(identity):
                checkout.append([call, receipt, tool, *identity])

    return {"user_text_event_ids": spoken_user, "message_call_receipt_and_same_step_duplicate_text": delivered,
            "agent_text_without_matching_confirmed_message_in_this_projection": sorted(set(agent_text) - confirmed_wrappers),
            "other_tool_argument_event_ids": other_calls,
            "call_to_receipt": [[call, cells[0]] for call, cells in replies.items()],
            "catalog_receipt_product_variant_and_published_fact_keys": catalog,
            "action_call_receipt_name_product_and_variant": checkout}
