"""Synthetic checks only. All values are fictitious."""
from copy import deepcopy
from delivery_date import derive


def main():
    request = {
        "operation": "amazon.show_orders",
        "account_scope_witness": "synthetic-account",
        "query": "",
        "sort_by": "-created_at",
        "page_limit": 3,
        "page_index": 0,
        "receipt_id": "synthetic-receipt",
        "complete_native_response": True,
    }
    example = {
        "task": "81be677_3",
        "task_clock": "2089-01-01T11:00:00",
        "task_clock_witness": "synthetic-clock",
        "account_scope_witness": "synthetic-account",
        "pages": [dict(request, orders=[
            {"order_id": 10, "created_at": "2089-01-01T09:00:00", "order_items": [
                {"expected_delivery_at": "2089-03-17T11:00:00"}]},
            {"order_id": 9, "created_at": "2088-12-31T10:00:00", "order_items": [
                {"expected_delivery_at": "2089-01-06T13:00:00", "delivered_at": "2089-01-05T10:00:00"},
                {"expected_delivery_at": "2089-01-04T11:00:00", "delivered_at": None}]},
        ])],
    }
    assert derive(example)["date_dd_mm"] == "06/01"
    trial = deepcopy(example)
    trial["pages"][0]["orders"][1]["order_items"].reverse()
    assert derive(trial) == derive(example)
    trial = deepcopy(example)
    trial["pages"][0]["page_limit"] = 2
    assert derive(trial)["state"] == "unknown"
    trial["pages"].append(dict(request, page_limit=2, page_index=1, receipt_id="page-1", orders=[]))
    assert derive(trial)["state"] == "determinate"
    trial = deepcopy(example)
    trial["pages"][0]["orders"][0]["created_at"] = "2088-12-31T21:00:00"
    assert derive(trial)["state"] == "unknown"
    trial = deepcopy(example)
    trial["pages"][0]["orders"][1]["order_items"][0].pop("expected_delivery_at")
    assert derive(trial)["state"] == "unknown"
    trial = deepcopy(example)
    trial["task_clock"] = "2089-01-01T11:00:00+05:00"
    assert derive(trial)["state"] == "unknown"
    assert derive({})["state"] == "unknown"
    for key, bad in (("query", "single product"), ("account_scope_witness", "another account"),
                     ("operation", "amazon.show_order"), ("complete_native_response", "true")):
        trial = deepcopy(example)
        trial["pages"][0][key] = bad
        assert derive(trial)["state"] == "unknown"
    print("12 synthetic projection checks passed; 0 benchmark instance values used.")


if __name__ == "__main__":
    main()
