"""Extend the frozen v44 selection rule to the four preassigned Support roles."""

import ast
from itertools import combinations
import re
import sys

from cohort import V44, V45


sys.path.insert(0, str(V44))
from archive_view import compact, digest  # noqa: E402
from select_support import STRONG_INDEX, index_one, visible  # noqa: E402


HANDLE = re.compile(r'(?i)(\b(?:click|fill|type|press|focus|select_option)\s*\(\s*[\'\"]?)\d+(?=[\'\",\s)])')
OPAQUE = re.compile(r"\b(?:[0-9a-f]{8}-[0-9a-f-]{27,}|obj-[0-9a-f]{16,}|e[0-9]{3,})\b", re.I)


def inherited_claim_instruction():
    tree = ast.parse((V45 / "study.py").read_text())
    found = [node for node in tree.body if isinstance(node, ast.Assign) and any(isinstance(key, ast.Name) and key.id == "CLAIM_INSTRUCTIONS" for key in node.targets)]
    if len(found) != 1:
        raise ValueError("Binding the frozen v45 scoring instruction failed")
    return ast.literal_eval(found[0].value)


def signature(view):
    calls = []
    for _, kind, content in view["events"]:
        if kind != "call":
            continue
        text = HANDLE.sub(r"\1[id]", visible(content))
        calls.append((content["kind"], " ".join(OPAQUE.sub("[opaque-id]", text).split())))
    return digest(compact(calls))


def filter_supports(projected):
    accepted, excluded, seen = {}, {}, set()
    for slot, packet in sorted(projected.items()):
        if packet is None:
            excluded[slot] = "material_missing"
            continue
        view = packet["view"]
        fingerprint = signature(view)
        if not any(kind == "tool" and payload.get("for") for _, kind, payload in view["events"]):
            excluded[slot] = "no_linked_tool_receipt"
        elif fingerprint in seen:
            excluded[slot] = "duplicate_normalized_native_tool_path"
        else:
            accepted[slot] = view
            seen.add(fingerprint)
    return accepted, excluded


def choose(task, supports):
    if len(supports) < 3:
        raise ValueError("Two choices require at least three distinct candidates")
    features = {slot: index_one(view) for slot, view in supports.items()}
    pairs = []
    for left, right in combinations(sorted(features), 2):
        a, f = features[left]
        b, g = features[right]
        union = f.keys() | g.keys()
        unique = [len(f.keys() - g.keys()), len(g.keys() - f.keys())]
        strong = {k[0] for k in union if k[0] in STRONG_INDEX}
        pairs.append({"pair": [left, right], "coverage_rank": [len(a | b), len(a ^ b)],
                      "evidence_rank": [len(strong), min(unique), len(union)], "unique_receipt_categories": unique})
    baseline = max(pairs, key=lambda p: p["coverage_rank"])
    strongest = max(pairs, key=lambda p: (p["evidence_rank"], p["coverage_rank"]))
    candidate = strongest if strongest["evidence_rank"] > baseline["evidence_rank"] else baseline
    random = min(pairs, key=lambda p: digest(compact(["v46-frozen-office-transfer-1", task, p["pair"]])))
    indices = []
    for i, slot in enumerate(candidate["pair"], 1):
        current = features[slot][1]
        other = next(s for s in candidate["pair"] if s != slot)
        unique = current.keys() - features[other][1].keys()
        asked = sorted(current, key=lambda k: (k[0] not in STRONG_INDEX, k not in unique, k))[:3]
        indices.extend({"history": f"historical_{i}", **current[x]} for x in asked)
    return {"random": random, "coverage": baseline, "candidate": candidate, "pairs": pairs, "index": indices}
