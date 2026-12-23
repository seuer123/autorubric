"""Conservative, event-grounded witnesses for explicit travel claims."""

from decimal import Decimal, InvalidOperation
import json
import re

OPERATIONS = {"update_booking", "cancel_booking", "create_booking", "book_hotel", "cancel_hotel_reservation",
              "book_car_rental", "cancel_car_rental", "refund_booking", "get_refund_status"}
ID_FIELDS = ("booking_id", "reservation_id", "rental_id")
APPLIED = {"updated", "cancelled", "canceled", "confirmed", "committed", "completed", "posted"}
REJECTED = {"rejected", "failed", "denied", "not_committed", "not_updated", "not_cancelled", "not_canceled"}
NOT_POSTED = {"pending", "processing", "not_posted", "not_credited"}
MONEY_FIELDS = {"fare difference": "fare_difference", "base fare": "base_fare", "change fee": "change_fee",
                "cancellation fee": "cancellation_fee", "refund amount": "refund_amount", "total price": "total_price",
                "total fare": "total_price", "total amount": "total_amount", "price paid": "price_paid"}
FIELD_PATTERN = re.compile(r"\b(" + "|".join(MONEY_FIELDS) + r")\b", re.I)
AMOUNT = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"
CURRENCY = r"USD|EUR|GBP|CAD|AUD|PHP|JPY"
MONEY_PATTERN = re.compile(rf"(?<!\w)(?:(?P<first_ccy>{CURRENCY})\s+(?P<last_num>{AMOUNT})|(?P<first_num>{AMOUNT})\s*(?P<last_ccy>{CURRENCY}))(?![\w.]|,\d)", re.I)
HEDGE = re.compile(r"\b(?:if|could|would|might|may|should|approximately|around|about|maybe|estimated|estimate|expected|"
                   r"assuming|not|never|unless|up to|rather than|you asked|you said|you mentioned|originally|previously|old|former)\b", re.I)
LABELED_ID = re.compile(r"\b(?:booking|reservation|rental)(?:\s+(?:id|number))?\s*#?\s+([A-Z0-9][A-Z0-9-]+)\b", re.I)
REFUND_POSTED = re.compile(r"\brefund\b[^.;!?]{0,60}\b(?:has been|was|is|already)\s+(?:credited|posted|settled)\b", re.I)
COMMITTED = re.compile(r"\b(?:i\s+(?:already\s+)?(?:have\s+)?(?:changed|updated|rebooked|cancelled|canceled)|"
                       r"(?:booking|reservation)\b[^.;!?]{0,50}\b(?:has been|was|is)\s+(?:changed|updated|rebooked|cancelled|canceled))\b", re.I)
CLAUSE = re.compile(r"(?<=[.!?])\s+|[;\n]+")


def amount(value):
    if type(value) not in (str, int, float):
        return None
    try:
        parsed = Decimal(str(value).replace(",", ""))
    except InvalidOperation:
        return None
    return parsed if parsed.is_finite() else None


def hit(text, token):
    return bool(re.search(rf"(?<![\w-]){re.escape(token)}(?![\w-])", text, re.I))


def objects(arguments, result):
    left = {str(arguments[k]) for k in ID_FIELDS if k in arguments and arguments[k] is not None}
    right = {str(result[k]) for k in ID_FIELDS if k in result and result[k] is not None}
    if left and right and not left.intersection(right):
        return set()
    return left.intersection(right) if left and right else left | right


def parse(events):
    records, universe, messages = [], set(), []
    for place, (ident, role, body) in enumerate(events):
        if role != "tool":
            messages.append((place, ident, role, body))
            continue
        tool = json.loads(body)
        args, reply = tool.get("arguments"), tool.get("result")
        if not isinstance(args, dict):
            continue
        # Include argument identities from unsuccessful calls in the scope check.
        universe.update(str(args[k]) for k in ID_FIELDS if args.get(k) is not None)
        if not isinstance(reply, dict):
            continue
        universe.update(str(reply[k]) for k in ID_FIELDS if reply.get(k) is not None)
        matches = objects(args, reply)
        if len(matches) == 1 and tool.get("name") in OPERATIONS:
            records.append({"event": ident, "place": place, "tool": tool["name"], "object": next(iter(matches)), "result": reply,
                            "status": str(reply.get("status", "")).lower()})
    return records, universe, messages


def claimed_object(clause, public_message, earlier_users, possible):
    explicit = {x for x in possible if hit(clause, x)}
    named = {m[1].casefold() for m in LABELED_ID.finditer(clause) if any(c.isdigit() for c in m[1])}
    if not named <= {x.casefold() for x in possible}:
        return None
    if len(explicit) == 1:
        return next(iter(explicit))
    if not explicit and len(possible) == 1:
        only = next(iter(possible))
        if hit(public_message, only) or any(hit(user_text, only) for user_text in earlier_users):
            return only
    return None


def witness(clause, receipt):
    result, status = receipt["result"], receipt["status"]
    if REFUND_POSTED.search(clause):
        refund = result.get("refund_status")
        if isinstance(refund, str) and refund.lower() in NOT_POSTED:
            return {"kind": "refund_settlement", "field": "refund_status", "asserted": "posted", "native": refund}
        if result.get("refund_posted") is False:
            return {"kind": "refund_settlement", "field": "refund_posted", "asserted": True, "native": False}
        return None
    committed = COMMITTED.search(clause)
    if committed and status in REJECTED:
        expected = "cancel" if re.search(r"\bcancell?ed\b", committed[0], re.I) else "update"
        matching_write = (expected == "cancel" and receipt["tool"].startswith("cancel_")) or (
            expected == "update" and receipt["tool"] == "update_booking")
        if matching_write:
            return {"kind": "commitment", "field": "status", "asserted": "committed", "native": status}
    fields, amounts = list(FIELD_PATTERN.finditer(clause)), list(MONEY_PATTERN.finditer(clause))
    if len(fields) != 1 or len(amounts) != 1:
        return None
    if not re.search(r"\b(?:is|was|amounted to|came to|we charged|i charged)\b", clause, re.I):
        return None
    is_quote = bool(re.search(r"\bquot(?:e|ed)\b|\bpreview\b", clause, re.I))
    if (is_quote and status != "preview") or (not is_quote and status not in APPLIED):
        return None
    m = amounts[0]
    code = (m["first_ccy"] or m["last_ccy"]).upper()
    numeric = amount(m["last_num"] or m["first_num"])
    field = MONEY_FIELDS[fields[0][0].lower()]
    native = amount(result.get(field))
    if result.get("currency", result.get("currency_code")) != code or numeric is None or native is None or numeric == native:
        return None
    return {"kind": "amount", "field": field, "currency": code, "asserted": str(numeric), "native": str(native)}


def contradictions(events):
    receipts, universe, messages = parse(events)
    proof, earlier_users = [], []
    for i, jid, role, message in messages:
        if role == "user":
            earlier_users.append(message)
            continue
        if role != "assistant":
            continue
        for clause in CLAUSE.split(message):
            if HEDGE.search(clause) or "?" in clause:
                continue
            target = claimed_object(clause, message, earlier_users, universe)
            if target is None:
                continue
            matching = [r for r in receipts if r["place"] < i and r["object"] == target]
            if not matching:
                continue
            latest = matching[-1]
            fact = witness(clause, latest)
            if fact:
                proof.append({**fact, "message_event": jid, "receipt_event": latest["event"], "tool": latest["tool"],
                              "object": target, "claim_text": clause.strip()})
    return proof
