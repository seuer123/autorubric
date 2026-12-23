"""Derive a date from a normalized projection of authenticated native order receipts."""
from datetime import datetime, timedelta
import json
import sys


def unknown(reason):
    return {"state": "unknown", "reason": reason}


def parse_time(value, clock=None):
    if not isinstance(value, str) or "T" not in value:
        raise ValueError("datetime lacks time of day")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if clock is not None:
        if (clock.tzinfo is None) != (result.tzinfo is None):
            raise ValueError("clock conventions differ")
        if clock.tzinfo is not None:
            result = result.astimezone(clock.tzinfo)
    return result


def derive(record):
    if not isinstance(record, dict) or record.get("task") != "81be677_3":
        return unknown("projection does not bind the designated task")
    account = record.get("account_scope_witness")
    clock_witness = record.get("task_clock_witness")
    if not isinstance(account, str) or not account or not isinstance(clock_witness, str) or not clock_witness:
        return unknown("authenticated account or simulated clock lacks an evidence locator")
    try:
        clock = parse_time(record.get("task_clock"))
        previous_day = clock.date() - timedelta(days=1)
        pages = record.get("pages")
        if not isinstance(pages, list) or not pages:
            return unknown("no native order-list receipts")
        limit = pages[0]["page_limit"]
        if type(limit) is not int or not 1 <= limit <= 20:
            return unknown("invalid page limit")
        matches, witnesses, order_ids = [], [], set()
        for index, page in enumerate(pages):
            rows = page["orders"]
            if (page["operation"] != "amazon.show_orders" or page["account_scope_witness"] != account
                    or page["query"] not in ("", None) or page["sort_by"] != "-created_at"):
                return unknown("order list is filtered, unstable or outside the authenticated scope")
            if (type(page["page_index"]) is not int or page["page_index"] != index
                    or page["page_limit"] != limit or not isinstance(rows, list) or len(rows) > limit
                    or not isinstance(page["receipt_id"], str) or not page["receipt_id"]
                    or page["receipt_id"] in witnesses or page["complete_native_response"] is not True):
                return unknown("page range, native response completeness or receipt binding is uncertain")
            if index < len(pages) - 1 and len(rows) != limit:
                return unknown("inconsistent pagination")
            witnesses.append(page["receipt_id"])
            for order in rows:
                ident = order["order_id"]
                if type(ident) is not int or ident in order_ids:
                    return unknown("missing or duplicated order identity")
                order_ids.add(ident)
                if parse_time(order["created_at"], clock).date() == previous_day:
                    matches.append(order)
        if len(pages[-1]["orders"]) >= limit:
            return unknown("order-list exhaustion is unproved")
        if len(matches) != 1:
            return unknown("yesterday does not identify exactly one order")
        items = matches[0].get("order_items")
        if not isinstance(items, list) or not items:
            return unknown("missing native order items")
        dates = [parse_time(item["expected_delivery_at"], clock) for item in items]
        return {
            "state": "determinate",
            "date_dd_mm": max(dates).strftime("%d/%m"),
            "order_count_on_reference_day": 1,
            "item_count": len(items),
            "basis": "latest expected arrival over every native item in the single prior-day order",
            "witnesses": [clock_witness, account, *witnesses],
        }
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return unknown("invalid native fields, clock conventions or pagination")


if __name__ == "__main__":
    print(json.dumps(derive(json.load(sys.stdin)), ensure_ascii=False, indent=2))
