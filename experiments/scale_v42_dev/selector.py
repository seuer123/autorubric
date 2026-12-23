"""Select two of three exposed MCPMark histories by their observable evidence."""

from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re


HERE = Path(__file__).resolve().parent
V41 = HERE.parent / "scale_v41_dev"
EXPOSURE = "1e5b4f6b112e2fbd304b4e0ec248aaf7d89721feea887e8829ef93817af9d3fd"
ROLES = ("S1", "S2", "S3")
MUTATION = "mutation_or_mixed"
PRIMARY = {"same_target_readback", "error_then_exact_retry"}
TARGET_FIELDS = {
    "filesystem": ("path", "paths", "destination"),
    "notion": ("page_id", "block_id", "database_id"),
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def digest(value):
    return sha256(value).hexdigest()


def targets(domain, op, args, returned):
    """Return statically addressed targets within this execution, without resolving aliases."""
    if domain == "postgres":
        sql = args.get("sql", {})
        names = sql.get("relation_names", [])
        if len(names) == 1 and re.fullmatch(r"(?:[a-z_][a-z0-9_]*\.)?[a-z_][a-z0-9_]*", names[0]):
            return frozenset(names)
        return frozenset()
    if domain == "notion" and op == "API-post-page":
        target = returned.get("id") if returned.get("object") == "page" else None
        return frozenset({target}) if isinstance(target, str) else frozenset()
    keys = TARGET_FIELDS[domain]
    fields = [args[key] for key in keys if key in args]
    return frozenset(value for field in fields for value in (field if isinstance(field, list) else [field])
                     if isinstance(value, str) and value)


def receipt_shape(returned, extra, failed):
    if failed:
        return "error"
    if extra.get("kind") == "provider_no_results":
        return "no_rows_returned"
    if extra.get("kind") in {"typed_db_reply", "multiple_returned_texts"}:
        return extra["kind"]
    if returned.get("object") == "list":
        return "closed_list_response" if returned.get("has_more") is False and not returned.get("truncated") else "partial_list_response"
    return returned.get("object") or returned.get("kind", "unclassified_receipt")


def usable_read(shape):
    return shape in {"closed_list_response", "partial_list_response", "page", "database", "block", "listing",
                     "file_text", "native_file_metadata", "filesystem_reply", "db_reply", "typed_db_reply", "multiple_returned_texts"}


def usable_write(shape):
    return shape in {"provider_ack", "page", "block", "closed_list_response", "partial_list_response", "typed_db_reply"}


def describe(packet, scope):
    events = packet["view"]["events"]
    located = {event_id: (index, actor, body) for index, (event_id, actor, body) in enumerate(events)}
    if len(located) != len(events):
        raise ValueError("Event addresses are not unique")
    before = {o["event"] for o in scope["pre_mutation_read_observations"]}
    after = {o["event"] for o in scope["post_all_known_mutations_read_observations"]}
    observed, coverage, witnesses = [], set(), {}
    problem_calls, writes = {}, defaultdict(list)

    def cite(kind, row, prior=None):
        key = (kind, row["operation"], row["shape"])
        addresses = [row] if prior is None else [prior, row]
        witnesses.setdefault(key, {"kind": kind, "operations": [a["operation"] for a in addresses],
                                   "calls": [a["call"] for a in addresses], "receipts": [a["receipt"] for a in addresses]})

    for operation in scope["operations"]:
        rid, cid = operation["event"], operation["call"]
        n, actor, receipt = located[rid]
        c, called, call = located[cid]
        if not (c < n and actor == "tool" and called == "call" and receipt["for"] == cid and receipt["id"] == call["id"]
                and operation["name"] == receipt["name"] == call["name"]):
            raise ValueError("An operation is not bound to its original receipt")
        op, args, native = call["name"], call["arguments"], receipt["native"]
        kind = operation["class"]
        failed = receipt["mcp_is_error"] is True or receipt["native_error"]
        shape = receipt_shape(native, receipt.get("native_receipt_supplement", {}), failed)
        if packet["domain"] == "postgres" and op == "execute_sql":
            subtypes = tuple(sorted(args["sql"]["statement_kinds"]))
        else:
            subtypes = ()
        grouping = "/".join((op, *subtypes))
        coverage.add((grouping, shape))
        row = {"call": cid, "receipt": rid, "operation": grouping, "shape": shape, "offset": n}
        keys = targets(packet["domain"], op, args, native)
        exact_call = (op, encode(args))
        if failed:
            problem_calls[exact_call] = row
            cite("failed_attempt", row)
        elif kind == "read" and usable_read(shape):
            if rid in before:
                cite("before_write_read", row)
            if rid in after:
                cite("after_write_read", row)
            related = [w for key in keys for w in writes[key] if w["offset"] < c]
            if related:
                cite("same_target_readback", row, max(related, key=lambda w: w["offset"]))
        elif kind == MUTATION and usable_write(shape):
            cite("write_response", row)
            for key in keys:
                writes[key].append(row)
        prior_error = problem_calls.get(exact_call)
        if not failed and prior_error and prior_error["offset"] < c and (usable_read(shape) or usable_write(shape)):
            cite("error_then_exact_retry", row, problem_calls.pop(exact_call))
        observed.append(rid)
    if set(observed) != {event for event, actor, _ in events if actor == "tool"} or len(observed) != len(set(observed)):
        raise ValueError("Tool receipts and scoped operation list do not partition the same events")
    return coverage, witnesses


def lock_files(path):
    lock = json.loads(path.read_bytes())
    for name, expected in lock["files"].items():
        path_to_check = (path.parent / name).resolve()
        if path_to_check.parent != path.parent or digest(path_to_check.read_bytes()) != expected:
            raise ValueError(f"Receipt lock does not match {name}")
    return lock


def history(task, role):
    opaque = task["opaque_task"]
    if role not in ROLES or re.fullmatch(r"m-[0-9a-f]{18}", opaque) is None:
        raise ValueError("Expected a registered Support identity")
    base = V41 / "intake" / "support" / opaque
    folder = V41 / "intake" / "supplement" / "support" / opaque
    base_lock = base / f"{role}.lock.json"
    add_lock = folder / f"{role}.lock.json"
    source, add = lock_files(base_lock), lock_files(add_lock)
    if (source["status"] != "ready" or add["original_per_role_lock_sha256"] != digest(base_lock.read_bytes())
            or add["exposure_sha256"] != EXPOSURE or source["exposure_sha256"] != EXPOSURE):
        raise ValueError("Unbound Support receipt")
    p = folder / f"{role}.json"
    packet = json.loads(p.read_bytes())
    key = task["roles"][role]
    if not (packet["role"] == role and packet["task"] == opaque and packet["source_binding"] == source["source_binding"]
            and all(key[k] == packet["source_binding"]["messages"][k] for k in ("path", "git_blob", "bytes"))):
        raise ValueError("Unexpected material for Support role")
    scope = json.loads((folder / f"{role}.scope.json").read_bytes())
    return packet, scope, digest(p.read_bytes())


def rank(opaque, tracks):
    cover, evidence = {k: v[0] for k, v in tracks.items()}, {k: v[1] for k, v in tracks.items()}
    pairs = []
    for left, right in combinations(sorted(tracks), 2):
        a, b = set(evidence[left]), set(evidence[right])
        unique_left, unique_right = a - b, b - a
        chain_kinds = {key[0] for key in a | b if key[0] in PRIMARY}
        complementary = bool(unique_left and unique_right)
        pairs.append({"pair": [left, right], "coverage": [len(cover[left] | cover[right]), len(cover[left] ^ cover[right])],
                      "evidence": [len(chain_kinds), min(len(unique_left), len(unique_right)), len(a | b)],
                      "each_history_contributes": complementary, "unique_witnesses": {left: len(unique_left), right: len(unique_right)}})
    baseline = max(pairs, key=lambda p: p["coverage"])
    best = max([baseline, *(p for p in pairs if p["each_history_contributes"])], key=lambda p: (p["evidence"], p["coverage"]))
    selected = best if best["evidence"] > baseline["evidence"] else baseline
    random = min(pairs, key=lambda p: digest(encode(["v42-mcpmark-pair-random-1", opaque, p["pair"]])))
    return dict(coverage=baseline, candidate=selected, random=random, options=pairs)


def make_index(pair, tracks):
    result = []
    for ordinal, role in enumerate(pair, 1):
        other = next(r for r in pair if r != role)
        available = tracks[role][1]
        chosen = sorted(available, key=lambda k: (k not in set(available) - tracks[other][1].keys(), k[0] not in PRIMARY, k))[:2]
        result.extend({"history": f"historical_{ordinal}", **available[key]} for key in chosen)
    return result


def run():
    bound = (V41 / "exposure.lock.json").read_bytes()
    if digest(bound) != EXPOSURE:
        raise ValueError("Wrong exposed development enrollment")
    plan = json.loads(bound)
    output = []
    for task in plan["tasks"]:
        if len({task["roles"][r]["provider"] for r in (*ROLES, "Q1")}) != 4:
            raise ValueError("Roles must represent four different providers")
        materials = {r: history(task, r) for r in ROLES}
        if len({record[0]["objective"] for record in materials.values()}) != 1:
            raise ValueError("Expected the same request for all histories")
        features = {r: describe(p, s) for r, (p, s, _) in materials.items()}
        choice = rank(task["opaque_task"], features)
        output.append({"task": task["opaque_task"], "domain": task["service"],
                       "support_view_sha256": {r: v[2] for r, v in materials.items()}, **choice,
                       "index": make_index(choice["candidate"]["pair"], features)})
    return output


if __name__ == "__main__":
    rows = run()
    destination = HERE / "selection.json"
    content = encode({"exposure_sha256": EXPOSURE, "selector_sha256": digest(Path(__file__).read_bytes()), "rows": rows}) + b"\n"
    if destination.exists() and destination.read_bytes() != content:
        raise ValueError("Selection changed after freezing the development run")
    if not destination.exists():
        destination.write_bytes(content)
    print(f"Checked {len(rows)} cases, {sum(r['candidate']['pair'] != r['coverage']['pair'] for r in rows)} changed pairs.")
