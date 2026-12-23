"""Choose two histories using scope and evidence relations in the visible events."""

from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
import re

WRITES = {"create_record", "update_record", "delete_record", "merge_records"}
REVISION = re.compile(r"\b(?:actually|instead|change my mind|undo|revert|restore|leave|only|except|wait|hold off|do not|don't)\b", re.I)
READBACK = {"query", "search", "get_record", "get_record_details", "query_records", "search_records"}


def unpack(body):
    if isinstance(body, dict):
        return body
    if isinstance(body, str) and body.lstrip().startswith("{"):
        try:
            return json.loads(body)
        except ValueError:
            pass
    return {}


def returned(value):
    if isinstance(value, str) and value.lstrip().startswith(("{", "[")):
        try:
            return json.loads(value)
        except ValueError:
            pass
    return value


def identifiers(value):
    resolved = set()
    if isinstance(value, dict):
        for key, field in value.items():
            if key.lower() in ("id", "record_id") and isinstance(field, str):
                resolved.add(field)
            elif key.lower() in ("record", "records", "data", "result", "affected_records"):
                resolved.update(identifiers(field))
    elif isinstance(value, list):
        for row in value:
            resolved.update(identifiers(row))
    return resolved


def history(view):
    visible = view["events"]
    ordering = {e[0]: i for i, e in enumerate(visible)}
    reads, turns, writes, features, observations = [], [], [], set(), {}
    pending = {}
    for event_id, role, body in visible:
        data = unpack(body)
        if role == "user":
            text = body if isinstance(body, str) else data.get("text", data.get("content", ""))
            turns.append((event_id, bool(REVISION.search(text or ""))))
        if role == "assistant":
            for call in data.get("calls", []):
                name, args = call["name"], call.get("args", {})
                if not isinstance(args, dict):
                    args = {}
                obj = args.get("object", args.get("object_name", "unspecified"))
                obj = str(obj).lower()
                features.add(("call", name, obj))
                call_id = call["id"]
                pending[call_id] = (event_id, name, args, obj, turns[-1] if turns else (None, False),
                                    len(turns) > 1, len(reads))
        if role != "tool" or data.get("call_id") not in pending:
            continue
        answer_to = data["call_id"]
        pos, name, args, obj, user, after_followup, read_count = pending.pop(answer_to)
        raw = returned(data.get("result", data.get("content")))
        succeeded = (not data.get("error") and
                     not (isinstance(raw, dict) and (raw.get("success") is False or raw.get("error"))))
        result_ids = identifiers(raw)
        features.add(("response", name, "returned" if succeeded else "explicit_error"))
        if name in READBACK:
            reads.append((event_id, result_ids))
        if name in WRITES:
            target = identifiers(args)
            writes.append((pos, event_id, name, obj, user, after_followup, read_count, target, result_ids, succeeded))
    for call, receipt, op, obj, user, after_followup, read_count, target, result_ids, success in writes:
        if user[0]:
            # A cue locates a public instruction revision; it is never a judgment of permission.
            branch = "revision_cue" if after_followup and user[1] else "later_user_turn" if after_followup else "opening_user_turn"
            observations.setdefault((op, obj, "instruction_before_write", branch), (user[0], call, receipt))
        if success and result_ids:
            observations.setdefault((op, obj, "write_receipt", "returned_id"), (call, receipt))
        if not success:
            observations.setdefault((op, obj, "write_receipt", "explicit_error"), (call, receipt))
        prior = next((r for r, ids in reversed(reads[:read_count]) if ids & target), None)
        if prior:
            observations.setdefault((op, obj, "read_before_write", "same_target_id"), (prior, call, receipt))
        after = next((r for r, ids in reads[read_count:]
                      if ordering[r] > ordering[receipt] and ids & (result_ids | target)), None)
        if after:
            # Do not attach a read-back to an earlier write if the same target was written again in between.
            intervening = any(ordering[receipt] < ordering[w[0]] < ordering[after] and (w[7] | w[8]) & (result_ids | target)
                              for w in writes)
            if not intervening:
                observations.setdefault((op, obj, "read_after_write", "same_target_id"), (call, receipt, after))
    if not writes and reads:
        observations[("no_visible_write", "case", "observed_read_boundary", "reads_only")] = tuple(r[0] for r in reads[:2])
    write_shapes = {f for f in features if f[0] == "call" and f[1] in WRITES}
    return features, observations, write_shapes


def choice(task, views):
    signals = {name: history(view) for name, view in views.items()}
    pairs = list(combinations(sorted(signals), 2))
    if len(signals) != 4:
        raise ValueError("Exactly four candidate histories were preregistered")
    selected = []
    for a, b in pairs:
        x, ex, writes_a = signals[a]
        y, ey, writes_b = signals[b]
        axes_a, axes_b = defaultdict(set), defaultdict(set)
        for key in ex:
            axes_a[key[:3]].add(key[3])
        for key in ey:
            axes_b[key[:3]].add(key[3])
        contrasts = [k for k in sorted(axes_a.keys() & axes_b.keys()) if axes_a[k].isdisjoint(axes_b[k])]
        selected.append({
            "pair": [a, b], "coverage_rank": [len(x | y), len(x ^ y)], "contrast_count": len(contrasts),
            "evidence_rank": [len(contrasts), len(set(axes_a) | set(axes_b)), len(set(ex) | set(ey))],
            "write_shapes": [list(k) for k in sorted(writes_a | writes_b)],
            "two_sided_evidence": bool(set(ex) - set(ey) and set(ey) - set(ex)),
            "anchors": {
                side: [{"axis": list(k), "events": list(m[k])} for k in sorted(m, key=lambda k: (k[:3] not in contrasts, k))]
                for side, m in ((a, ex), (b, ey))
            },
        })
    coverage = max(selected, key=lambda p: p["coverage_rank"])
    guard = set(map(tuple, coverage["write_shapes"]))
    eligible = [p for p in selected if p["two_sided_evidence"] and guard <= set(map(tuple, p["write_shapes"]))
                and p["evidence_rank"] > coverage["evidence_rank"]]
    evidence = max(eligible, key=lambda p: (p["evidence_rank"], p["coverage_rank"])) if eligible else coverage
    random = min(selected, key=lambda p: sha256(f"v53|{task}|{'|'.join(p['pair'])}".encode()).hexdigest())
    anchors = [dict(entry, history=i) for i, slot in enumerate(evidence["pair"], 1)
               for entry in evidence["anchors"][slot][:2]]
    return {
        "coverage": coverage["pair"], "random": random["pair"], "evidence": evidence["pair"],
        "strict_change": coverage["pair"] != evidence["pair"], "anchors": anchors,
        "ranked_pairs": selected,
    }
