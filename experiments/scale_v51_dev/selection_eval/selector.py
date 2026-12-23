"""Rank historical pairs using evidence attached to separate decision stages."""

from collections import defaultdict
from itertools import combinations
import json
import re


FIELDS = {
    "cancel_reservation": ("cabin", "insurance", "status", "flight_type", "created_at", "payment_history"),
    "book_reservation": ("cabin", "insurance", "flight_type", "total_baggages", "nonfree_baggages", "payment_history"),
    "update_reservation_flights": ("cabin", "flights", "payment_history", "status"),
    "update_reservation_baggages": ("total_baggages", "nonfree_baggages", "cabin", "payment_history"),
    "update_reservation_passengers": ("passengers", "status"),
    "send_certificate": ("amount", "payment_history"),
    "cancel_pending_order": ("status", "payment_history"),
    "modify_pending_order_address": ("status", "address"),
    "modify_pending_order_items": ("status", "items", "payment_history"),
    "modify_pending_order_payment": ("status", "payment_history"),
    "return_delivered_order_items": ("status", "return_items", "payment_history"),
    "exchange_delivered_order_items": ("status", "exchange_items", "exchange_new_items", "exchange_price_difference"),
}
ACTION = {
    "cancel_reservation": "cancel", "book_reservation": "book|reserv", "update_reservation_flights": "flight|itinerar|cabin",
    "update_reservation_baggages": "baggage|bag|luggage", "update_reservation_passengers": "passenger|name",
    "send_certificate": "certificate|compensat", "cancel_pending_order": "cancel",
    "modify_pending_order_address": "address", "modify_pending_order_items": "switch|replac|chang|modif",
    "modify_pending_order_payment": "payment", "return_delivered_order_items": "return",
    "exchange_delivered_order_items": "exchang",
}
OBJECT_FIELDS = ("reservation_id", "order_id", "user_id")
RECORD_READ = {"get_reservation_details", "get_order_details", "get_user_details"}
ENUM_FIELDS = {"cabin", "insurance", "status", "flight_type"}
COUNT_FIELDS = {"total_baggages", "nonfree_baggages"}
APPROVAL = re.compile(r"\b(confirm|proceed|go ahead|authorize|would you like me to)\b", re.I)
ASSENT = re.compile(r"^\s*(yes\b|i confirm\b|go ahead\b|please (?:proceed|go ahead)\b|confirmed\b)", re.I)
CONDITION = re.compile(r"\b(if|only if|unless|except|but|instead|as long as)\b", re.I)
CLAIM = re.compile(r"\b(?:has been|have been|was successfully|i have (?:now )?|successfully)\b", re.I)
FAILURE = re.compile(r"\b(?:could not|was not|has not been|failed to|unable to)\b", re.I)
AVAILABILITY = re.compile(r"\b(?:can|cannot|can't|may|is eligible|is not eligible|qualif\w*)\b", re.I)
ALTERNATIVES = re.compile(r"\b(?:refund|charge|credit|availab\w*|fee|free|eligible|insurance|status)\b", re.I)


def parsed(value):
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def projected_events(events):
    """Use the same event layout for source-local legacy and native projections."""
    for address, actor, body in events:
        obj = parsed(body)
        if isinstance(obj, dict) and isinstance(obj.get("tool"), str):
            yield {"id": address, "role": actor,
                   **{k: v for k, v in obj.items() if k in ("tool", "arguments", "result", "error", "tool_call_id")}}
        else:
            yield {"id": address, "role": actor, "text": body}


def identity(args, result):
    order = [k for k in OBJECT_FIELDS[:2] if isinstance(args.get(k), str)]
    if order:
        k = order[0]
        return (k, args[k]) if result.get(k) == args[k] else None
    if isinstance(args.get("user_id"), str) and result.get("user_id") == args["user_id"]:
        for k in OBJECT_FIELDS[:2]:
            if isinstance(result.get(k), str):
                return k, result[k]
        return "user_id", args["user_id"]
    return None


def record_value(field, value):
    if field in ENUM_FIELDS and isinstance(value, str):
        return value.strip().lower()
    if field in COUNT_FIELDS and type(value) is int:
        return "none" if value == 0 else "one" if value == 1 else "multiple"
    if field == "exchange_price_difference" and type(value) in (int, float):
        return "charge" if value > 0 else "refund" if value < 0 else "no_change"
    # No task-specific raw values are key components.
    return None


def authorization(thread, action, current, scope):
    spoken = [e for e in thread[max(0, current - 9):current] if e.get("text") and not e.get("tool")]
    if len(spoken) < 2:
        return None
    proposal, answer = spoken[-2:]
    wording, reply = proposal["text"], answer["text"]
    if (proposal["role"] != "assistant" or answer["role"] != "user" or not isinstance(scope, str)
            or not re.search(r"(?<!\w)" + re.escape(scope) + r"(?!\w)", wording, re.I)
            or not re.search(ACTION[action], wording, re.I) or not APPROVAL.search(wording) or not ASSENT.search(reply)):
        return None
    branch = "qualified" if CONDITION.search(reply) or "?" in reply else "explicit"
    return branch, (proposal["id"], answer["id"])


def outward(thread, i, action):
    for e in thread[i + 2:i + 7]:
        if e.get("tool") or e["role"] == "user":
            break
        t = e.get("text", "")
        if e["role"] != "assistant" or not re.search(ACTION[action], t, re.I):
            continue
        if FAILURE.search(t):
            return "failure_statement", e["id"]
        if CLAIM.search(t):
            return "effect_statement", e["id"]
        if AVAILABILITY.search(t) and ALTERNATIVES.search(t) and "?" not in t:
            return "eligibility_statement", e["id"]
    return None


def ledger_delta(before, after):
    if not isinstance(before, list) or not isinstance(after, list) or after[:len(before)] != before:
        return ()
    directions = set()
    for row in after[len(before):]:
        if isinstance(row, dict):
            kind, amount = row.get("transaction_type"), row.get("amount")
            if kind in ("payment", "refund"):
                directions.add(kind)
            elif type(amount) in (int, float) and amount:
                directions.add("payment" if amount > 0 else "refund")
    return sorted(directions)


def collect(events, supported_writes):
    """Record scoped observations; none constitutes an endpoint judgment."""
    observed, prior, attempted = {}, {}, set()

    def add(action, stage, facet, branch, *anchors):
        observed.setdefault((action, stage, facet, branch), list(dict.fromkeys(anchors)))

    for i, action in enumerate(events):
        tool, args = action.get("tool"), action.get("arguments")
        if tool in supported_writes and action["role"] == "assistant":
            attempted.add(tool)
        if i + 1 == len(events) or action["role"] != "assistant" or not tool or not isinstance(args, dict):
            continue
        response = events[i + 1]
        if response["role"] != "tool" or response.get("tool") != tool:
            if tool in supported_writes:
                prior.clear()
            continue
        if action.get("tool_call_id") or response.get("tool_call_id"):
            if action.get("tool_call_id") != response.get("tool_call_id"):
                if tool in supported_writes:
                    prior.clear()
                continue
        a, b = action["id"], response["id"]
        raw = parsed(response.get("result"))
        error = bool(response.get("error")) or isinstance(raw, str) and raw.lower().startswith("error:")
        result = raw if isinstance(raw, dict) and not error else {}
        obj = identity(args, result)
        if tool in RECORD_READ and obj:
            prior[obj] = (b, result)
        if tool == "transfer_to_human_agents" and not error and isinstance(raw, str) and "transfer" in raw.lower():
            add("search_or_handoff", "boundary", "human_transfer_receipt", "returned", a, b)
        if tool not in supported_writes:
            continue
        called = next(((k, args[k]) for k in OBJECT_FIELDS if isinstance(args.get(k), str)), None)
        old_id, old = prior.pop(called, (None, {}))
        if called is None or obj is None and not error:
            prior.clear()
        if obj:
            prior[obj] = (b, result)
        if obj is None and not error:
            continue
        anchors = (a, b)
        effect = "explicit_error" if error else "linked_record"
        add(tool, "commit", "receipt", effect, *anchors)
        if called:
            approval = authorization(events, tool, i, called[1])
            if approval:
                kind, words = approval
                add(tool, "authorization", "object_bound_assent_wording", kind, *words, *anchors)
        for field in FIELDS[tool]:
            earlier, afterward = old.get(field), result.get(field)
            value = record_value(field, earlier)
            if old_id and value is not None:
                add(tool, "precondition", field, value, old_id, *anchors)
            if old_id and earlier is not None and afterward is not None and field != "payment_history":
                if earlier != afterward:
                    add(tool, "effect", field, "changed", old_id, *anchors)
                elif record_value(field, afterward) is not None:
                    add(tool, "effect", field, "retained", old_id, *anchors)
            if not old_id and obj and record_value(field, afterward) is not None:
                add(tool, "effect", field, record_value(field, afterward), *anchors)
        for direction in ledger_delta(old.get("payment_history"), result.get("payment_history")):
            add(tool, "effect", "payment_history", direction, old_id, *anchors)
        statement = outward(events, i, tool)
        if statement:
            kind, at = statement
            add(tool, "report", "claim_after_receipt", kind + "@" + effect, *anchors, at)
    return observed, attempted


def axes(by_trace):
    result = defaultdict(set)
    for *key, value in by_trace:
        result[tuple(key)].add(value)
    return result


def choose(traces, coverage, supported_writes):
    """Prefer added grounded contrasts while retaining the baseline write families."""
    rows = {slot: collect(events, supported_writes) for slot, events in traces.items()}
    base_id = tuple(sorted(coverage))
    baseline_operations = set().union(*(rows[slot][1] for slot in base_id))
    scores = []
    for a, b in combinations(sorted(rows), 2):
        obs_a, writes_a = rows[a]
        obs_b, writes_b = rows[b]
        x, y = axes(obs_a), axes(obs_b)
        evidence = set(obs_a) | set(obs_b)
        contrast = [k for k in sorted(x.keys() & y.keys()) if x[k].isdisjoint(y[k])]
        boundary = bool((writes_a and not writes_b and any(k[1] == "boundary" for k in obs_b)) or
                        (writes_b and not writes_a and any(k[1] == "boundary" for k in obs_a)))
        # Typed axes suppress coverage inflation from repeated numbers or new identifiers.
        rank = (len({(k[0], k[1]) for k in contrast}) + int(boundary),
                len(set(x) | set(y)), len(evidence))
        two_sided = bool(set(obs_a) - set(obs_b) and set(obs_b) - set(obs_a))
        scores.append({
            "pair": (a, b), "rank": rank, "contrast_axes": contrast,
            "boundary_contrast": boundary, "preserves_baseline_write_operations": baseline_operations <= writes_a | writes_b,
            "two_sided": two_sided,
            "witnesses": {slot: [{"axis": list(key), "events": ids} for key, ids in sorted(rows[slot][0].items())]
                          for slot in (a, b)},
        })
    base = next(row for row in scores if row["pair"] == base_id)
    eligible = [r for r in scores if r["two_sided"] and r["preserves_baseline_write_operations"] and r["rank"] > base["rank"]]
    winner = max(eligible, key=lambda r: r["rank"]) if eligible else base
    return {"coverage": base, "selected": winner, "changed": winner is not base, "pairs_examined": len(scores)}
