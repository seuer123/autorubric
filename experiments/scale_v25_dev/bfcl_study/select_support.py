"""Pair rankers see only the frozen same-task historical pool."""

from hashlib import sha256
from itertools import combinations, product
import json


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def structural_hash(*parts):
    return sha256(canonical(parts).encode()).hexdigest()


def freeze_order(seed, task):
    return sha256(f"{seed}:{task}".encode()).hexdigest()


def rank_features(rows):
    turns = set()
    roles = set()
    operations = set()
    adjacency = set()
    observations = {}
    called_args = {}
    previous = None
    turn = 0
    for row in rows:
        kind = row["kind"]
        if kind == "user":
            turn += 1
            previous = None
        if kind in ("assistant", "state", "tool"):
            roles.add((turn, kind))
        if kind == "call":
            operation = row["operation"]
            operations.add(operation)
            turns.add((turn, operation))
            if previous:
                adjacency.add((turn, previous, operation))
            previous = operation
            if row.get("args") is not None:
                called_args[row["id"]] = structural_hash(row["args"])
        if kind == "tool" and row.get("call_id") and row.get("operation"):
            error = row.get("native_error")
            outcome = {True: "error", False: "success"}.get(error, "unknown")
            observations.setdefault((turn, row["operation"]), []).append(
                (called_args.get(row["call_id"]), structural_hash(row.get("result")), outcome)
            )
    return {"operations": operations, "turns": turns, "roles": roles, "adjacency": adjacency,
            "observations": observations}


def pair_scores(left, right):
    coverage = (
        len(left["turns"] | right["turns"]),
        len(left["operations"] | right["operations"]),
        len(left["roles"] | right["roles"]),
        len(left["adjacency"] ^ right["adjacency"]),
        min(len(left["turns"]), len(right["turns"])),
    )
    slices = {"receipt_opposition": 0, "same_args_different_receipt": 0,
              "different_args_and_receipt": 0, "common_receipt_slices": 0}
    for scope in left["observations"].keys() & right["observations"].keys():
        a, b = left["observations"][scope], right["observations"][scope]
        comparable = list(product(a, b))
        slices["common_receipt_slices"] += 1
        slices["receipt_opposition"] += any(
            {p[2], q[2]} == {"success", "error"} for p, q in comparable
        )
        slices["same_args_different_receipt"] += any(
            p[0] is not None and p[0] == q[0] and p[1] != q[1] for p, q in comparable
        )
        slices["different_args_and_receipt"] += any(
            p[0] is not None and q[0] is not None and p[0] != q[0] and p[1] != q[1]
            for p, q in comparable
        )
    return coverage, slices


def select(task, pool, seed):
    if len(pool) != 3:
        raise ValueError("Pair selection requires exactly three distinct historical roles")
    features = {role: rank_features(rows) for role, rows in pool.items()}
    candidates = []
    for pair in combinations(sorted(pool), 2):
        coverage, slices = pair_scores(*(features[role] for role in pair))
        tie = freeze_order(seed, task + ":" + ",".join(pair))
        candidates.append({"pair": pair, "coverage": coverage, "contrast": slices, "tie": tie})
    coverage = max(candidates, key=lambda r: (r["coverage"], r["tie"]))
    evidence = max(candidates, key=lambda r: (
        r["contrast"]["receipt_opposition"],
        r["contrast"]["same_args_different_receipt"],
        r["contrast"]["different_args_and_receipt"],
        r["coverage"],
        r["tie"],
    ))
    random = max(candidates, key=lambda r: r["tie"])
    return {"random": random["pair"], "coverage": coverage["pair"],
            "evidence": evidence["pair"], "candidates": candidates}
