"""Project native records for one bound development Support to non-sensitive evidence counts."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
sys.path.insert(0, str(EXP / "scale_v27_dev/appworld_scope"))
from public_fields import central, constants, get

LOCK = "8ce843ad09df07e6ceec6c5ba09ced719a7f1173a21ce483dad2b50a224ee610"
HEAD = re.compile(rb"(?m)^### Environment Interaction (\d+)[ \t]*\r?$")
BLOCK = re.compile(rb"(?ms)^\x60{3}python[^\S\n]*\n(.*?)^\x60{3}[ \t]*\r?\n\s*^\x60{3}[ \t]*\r?\n(.*?)^\x60{3}[ \t]*\r?$")
OPS = re.compile(rb"\bapis\.(amazon|api_docs|admin|supervisor)\.([a-z][a-z_]{1,60})\s*\(")
ORDER = {"amazon.show_orders", "amazon.show_order"}
CLOCK = {"supervisor.show_current_date", "supervisor.show_current_datetime", "supervisor.get_current_datetime",
         "supervisor.get_current_date", "supervisor.show_current_time"}
AUTH = {"amazon.login", "amazon.show_account", "supervisor.show_profile", "supervisor.show_account_passwords"}
DOC = {"api_docs.show_app_descriptions", "api_docs.show_api_descriptions", "api_docs.show_api_doc"}
CONTROL = {"supervisor.complete_task"}


def digest(b):
    return hashlib.sha256(b).hexdigest()


def registered():
    contents = (HERE / "registration.lock.json").read_bytes()
    assert digest(contents) == LOCK
    reg = json.loads(contents)
    for path, expected in reg["prerequisites"].items():
        assert digest((EXP / path).read_bytes()) == expected
    return reg


def native(reg):
    package = get(reg["archive"], reg["archive_bytes"])
    assert len(package) == reg["archive_bytes"] and digest(package) == reg["archive_sha256"]
    data = {}
    with central(package, constants()) as z:
        for field, r in reg["members"].items():
            assert "/tasks/81be677_3/" in r["path"]
            info = z.getinfo(r["path"])
            assert format(info.CRC, "08x") == r["crc32"] and info.file_size == r["bytes"]
            data[field] = z.read(info)
            if field in reg["versions"]:
                assert data[field].decode().strip() == reg["versions"][field] == "0.1.0"
    return data


def op_kind(op):
    if op in ORDER | CLOCK | AUTH | DOC | CONTROL:
        return op
    return op.partition(".")[0] + ".other_public_api"


def route_kind(url):
    path = urlsplit(url).path.rstrip("/")
    if path == "/amazon/orders":
        return "amazon.order_list"
    if re.fullmatch(r"/amazon/order/[^/]+", path):
        return "amazon.order_detail"
    if path.startswith("/supervisor/"):
        return "supervisor.framework"
    if path.startswith("/api_docs/"):
        return "api_docs.lookup"
    if path.startswith("/amazon/"):
        return "amazon.other"
    return "other"


def order_shape(operation, raw):
    try:
        try:
            result = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            result = ast.literal_eval(raw.decode())
    except (SyntaxError, ValueError, TypeError):
        return {"kind": "non_structured_order_response", "orders": 0, "items": 0, "items_with_expected_date": 0}
    if operation == "amazon.show_orders" and isinstance(result, list):
        rows = result
    elif operation == "amazon.show_order" and isinstance(result, dict) and "order_id" in result:
        rows = [result]
    else:
        return {"kind": "other_structure_or_error", "orders": 0, "items": 0, "items_with_expected_date": 0}
    n = 0
    with_dates = 0
    with_ids = 0
    with_created = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        with_ids += type(row.get("order_id")) is int
        with_created += isinstance(row.get("created_at"), str)
        items = row.get("order_items")
        if isinstance(items, list):
            n += len(items)
            with_dates += sum(isinstance(i, dict) and isinstance(i.get("expected_delivery_at"), str) for i in items)
    return {"kind": "typed_order_container", "orders": len(rows), "rows_with_id": with_ids,
            "rows_with_created_at": with_created, "items": n, "items_with_expected_date": with_dates}


def inspect(reg):
    data = native(reg)
    api = data["logs/api_calls.jsonl"]
    calls = []
    for line, source in enumerate(api.splitlines(), 1):
        if not source.strip():
            continue
        entry = json.loads(source)
        public_method = entry["method"].upper()
        assert public_method in {"GET", "POST", "PATCH", "PUT", "DELETE"}
        r = {"line": line, "method": public_method, "operation_class": route_kind(entry["url"])}
        if r["operation_class"] == "amazon.order_list":
            arg = entry.get("data")
            if isinstance(arg, dict):
                for key in ("page_index", "page_limit"):
                    if type(arg.get(key)) is int:
                        r[key] = arg[key]
                r["has_nonempty_query_filter"] = bool(arg.get("query"))
        calls.append(r)
    md = data["logs/environment_io.md"]
    headers = list(HEAD.finditer(md))
    assert headers
    events = []
    order_counts = []
    for i, h in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(md)
        m = BLOCK.search(md, h.end(), end)
        assert m, "environment code/output delimiter mismatch"
        source, output = m.groups()
        ops = [a.decode() + "." + b.decode() for a, b in OPS.findall(source)]
        assert len(ops) <= 1, "unregistered multi-operation block requires separate review"
        op = ops[0] if ops else None
        event = {"id": "IO" + h[1].decode(), "line": md.count(b"\n", 0, h.start()) + 1,
                 "operation": op_kind(op) if op else "unidentified",
                 "nonempty_output": bool(output.strip())}
        if op in ORDER:
            shape = order_shape(op, output.strip())
            event["order_response"] = shape
            order_counts.append(shape)
        else:
            event["inspection"] = "operation identity only; response content excluded"
        events.append(event)
    return {"task": reg["task"], "role": "additional development Support", "archive_sha256": reg["archive_sha256"],
            "registration_sha256": LOCK, "member_sha256": {key: digest(b) for key, b in data.items()},
            "versions": reg["versions"], "requests": calls, "environment_events": events,
            "order_lookups_http": sum(x["operation_class"] in ("amazon.order_list", "amazon.order_detail") for x in calls),
            "order_lookups_dispatched": len(order_counts), "orders_observed": sum(s["orders"] for s in order_counts),
            "item_etas_observed": sum(s["items_with_expected_date"] for s in order_counts)}


def main():
    projection = inspect(registered())
    raw = (json.dumps(projection, indent=2) + "\n").encode()
    path = HERE / "receipt_evidence.json"
    if path.exists():
        assert raw == path.read_bytes()
    else:
        path.write_bytes(raw)
    print(json.dumps({k: projection[k] for k in ("order_lookups_http", "order_lookups_dispatched", "orders_observed", "item_etas_observed")}))
    print([(e["id"], e["operation"]) for e in projection["environment_events"]])


if __name__ == "__main__":
    main()
