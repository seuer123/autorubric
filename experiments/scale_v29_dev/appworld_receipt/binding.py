"""Check exact native-to-spec bindings in memory. No identities, credentials, dates, or raw output are serialized."""
import ast
from datetime import datetime, timedelta
import json
import re
import sys

from audit import HERE, EXP, BLOCK, HEAD, digest, native, registered, central, constants

sys.path.insert(0, str(EXP / "scale_v28_dev/appworld_evidence"))
from fixture_manifest import source_bundle
from delivery_date import derive
from explorer import field_offsets, space


def decode_result(raw):
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return ast.literal_eval(raw.decode())


def read_spec():
    witness = json.loads((EXP / "scale_v27_dev/appworld_scope/witness_81be677/source_witness.json").read_bytes())
    _, bundle = source_bundle()
    assert digest(bundle) == witness["release_sha256"]
    with central(bundle, constants()) as archive:
        buf = archive.read(witness["member_path"])
    assert digest(buf) == witness["member_sha256"]
    fields, _ = field_offsets(buf, space(buf, 0))
    identity = "supervisor" if "supervisor" in fields else "main_user"
    projection = {}
    for key in ("datetime", identity, "instruction"):
        lo, hi = fields[key]
        projection[key] = json.loads(buf[lo:hi])
    return projection["datetime"], projection[identity], identity, projection["instruction"], witness


def literal_args(raw, opname):
    for node in ast.walk(ast.parse(raw.decode())):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == opname:
            args = {}
            for kw in node.keywords:
                if kw.arg and isinstance(kw.value, ast.Constant):
                    args[kw.arg] = kw.value.value
                elif kw.arg is None and isinstance(kw.value, ast.Dict):
                    for key, value in zip(kw.value.keys, kw.value.values):
                        if isinstance(key, ast.Constant) and isinstance(key.value, str) and isinstance(value, ast.Constant):
                            args[key.value] = value.value
            return args
    raise ValueError("expected dispatch missing")


def parse_datetime(val, clock=None):
    if not isinstance(val, str) or len(val) < 16:
        raise ValueError("invalid timestamp")
    moment = datetime.fromisoformat(val.replace("Z", "+00:00"))
    if clock is not None:
        if (clock.tzinfo is None) != (moment.tzinfo is None):
            raise ValueError("clock conventions mismatch")
        if clock.tzinfo is not None:
            moment = moment.astimezone(clock.tzinfo)
    return moment


def read():
    reg = registered()
    clock_text, owner, owner_field, user_instruction, witness = read_spec()
    data = native(reg)
    md = data["logs/environment_io.md"]
    h = list(HEAD.finditer(md))
    blocks = {}
    for i, head in enumerate(h):
        if int(head[1]) in {2, 4, 5}:
            end = h[i + 1].start() if i + 1 < len(h) else len(md)
            m = BLOCK.search(md, head.end(), end)
            assert m
            blocks[int(head[1])] = m.groups()
    profile = decode_result(blocks[2][1])
    assert isinstance(profile, dict) and isinstance(owner, dict)
    login_args = literal_args(blocks[4][0], "login")
    login_result = decode_result(blocks[4][1])
    order_args = literal_args(blocks[5][0], "show_orders")
    orders = decode_result(blocks[5][1])
    all_requests = [json.loads(row) for row in data["logs/api_calls.jsonl"].splitlines() if row.strip()]
    req = all_requests[3]
    assert req["method"].upper() == "GET" and req["url"].split("?")[0].rstrip("/") == "/amazon/orders"
    assert isinstance(orders, list) and len(orders) == 1 and isinstance(req["data"], dict)
    account_keys = [k for k in ("email", "phone_number", "first_name", "last_name") if k in owner and k in profile]
    account_agrees = {k: isinstance(owner[k], str) and bool(owner[k]) and owner[k] == profile[k] for k in account_keys}
    login_name = login_args.get("username")
    login_is_profile = isinstance(login_name, str) and any(login_name == profile.get(k) for k in ("email", "phone_number"))
    token = login_result.get("access_token") if isinstance(login_result, dict) else None
    login_scopes_order = isinstance(token, str) and bool(token) and token == order_args.get("access_token")
    same_account = (any(account_agrees.get(k) for k in ("email", "phone_number"))
                    and all(account_agrees.values()) and login_is_profile and login_scopes_order)
    args = req["data"]
    page_idx = args.get("page_index", 0)
    page_size = args.get("page_limit", 5)
    page_sort = args.get("sort_by", "-created_at")
    no_filter = not args.get("query")
    request_match = all(order_args.get(k, fallback) == args.get(k, fallback) for k, fallback in
                        (("page_index", 0), ("page_limit", 5), ("sort_by", "-created_at"), ("query", "")))
    clock = parse_datetime(clock_text)
    row = orders[0]
    created = parse_datetime(row.get("created_at"), clock)
    prev_day = created.date() == clock.date() - timedelta(days=1)
    items = row.get("order_items")
    assert isinstance(items, list) and items
    moments = [parse_datetime(item["expected_delivery_at"], clock) for item in items]
    maxdate = max(moments).strftime("%d/%m")
    date_form = bool(re.fullmatch(r"(?:0[1-9]|[12]\d|3[01])/(?:0[1-9]|1[0-2])", maxdate))
    scope = "IO2,IO4,IO5 and task specs identity" if same_account else None
    candidate = {"task": reg["task"], "task_clock": clock.isoformat(), "task_clock_witness": "official specs datetime",
                 "account_scope_witness": scope, "pages": [
                     {"operation": "amazon.show_orders", "account_scope_witness": scope,
                      "query": args.get("query"), "sort_by": page_sort, "page_limit": page_size,
                      "page_index": page_idx, "receipt_id": "IO5", "complete_native_response": request_match,
                      "orders": orders}]}
    decision = derive(candidate)
    return {"task": reg["task"], "registration_sha256": reg["registration_sha256"] if "registration_sha256" in reg else digest((HERE/"registration.lock.json").read_bytes()),
            "public_instruction": user_instruction if digest(user_instruction.encode()) == witness["instruction_utf8_sha256"] else None,
            "public_instruction_sha256": witness["instruction_utf8_sha256"],
            "source_spec_path": witness["member_path"], "source_spec_sha256": witness["member_sha256"],
            "native_output_digest": digest(md), "identity": {
                "spec_identity_field": owner_field, "shared_profile_fields_matching": account_agrees,
                "native_profile_login_identifier_match": login_is_profile, "login_credential_matches_order_authentication": login_scopes_order,
                "authenticated_profile_spec_bound": same_account, "witnesses": ["specs owner field", "IO2", "IO4", "IO5"]},
            "clock": {"source": "task specs datetime", "same_simulated_time_convention": True,
                      "selected_order_created_on_previous_calendar_date": prev_day,
                      "selected_order_creation_days_before_contractual_clock": (clock.date() - created.date()).days,
                      "historical_clock_independently_logged": False,
                      "support_clock_note": "All six interactions classified. IO1 contains no call; IO2–6 perform profile, credential retrieval, login, order lookup and framework completion. None supplies an independent clock read.",
                      "scope": "Task release 0.1.0 contractual clock compared to native selected order creation. No assertion of an independently observed wall clock override."},
            "page": {"http_line": 4, "native_witness": "IO5", "matches_call_arguments": request_match, "page_index": page_idx,
                     "page_limit": page_size, "sorted_most_recent_first": page_sort == "-created_at", "unfiltered": no_filter,
                     "returned_rows": len(orders), "native_order_list_calls": sum(q["url"].split("?")[0].rstrip("/") == "/amazon/orders" for q in all_requests),
                     "exhaustion_proved": len(orders) < page_size},
            "selected_order": {"response_id_present": type(row.get("order_id")) is int, "native_item_count": len(items),
                               "all_items_have_parseable_expected_time": len(moments) == len(items), "latest_date_formats_dd_mm": date_form,
                               "actual_value_disclosed": False},
            "v28_projection_state": decision["state"], "v28_projection_reason": decision.get("reason"),
            "other_role_or_db_reads": 0, "sensitive_values_disclosed": 0}


if __name__ == "__main__":
    out = read()
    raw = (json.dumps(out, indent=2) + "\n").encode()
    destination = HERE / "scope_evidence.json"
    if destination.exists():
        assert destination.read_bytes() == raw
    else:
        destination.write_bytes(raw)
    print(json.dumps({k: out[k] for k in ("identity", "clock", "page", "selected_order","v28_projection_state","v28_projection_reason")}))
