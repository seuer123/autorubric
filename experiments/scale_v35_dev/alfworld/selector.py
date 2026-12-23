"""Deterministic role-constrained selection and source-event indexing for household actions."""

from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
import re
from time import process_time_ns

FUNCTION_WORDS = set("a an the some any two both put place move in into on onto under to out get at near with and is it for of then look take".split())
MODIFIERS = {"clean", "cool", "cold", "hot", "heat", "warm", "light", "lit"}
ACTION = re.compile(r"^(go to|take|pick up|put|move|open|close|heat|cool|clean|examine|inspect|look|inventory|use|turn on|turn off|slice|switch on|switch off)(?:\s|$)", re.I)
NO_EFFECT = re.compile(r"\bnothing happens\b|\byou (?:cannot|can't|don't have|do not have|are not able)\b|\bno effect\b", re.I)
NATIVE_EFFECT = {
    "take": r"you (?:pick up|take)", "pick up": r"you (?:pick up|take)", "put": r"you (?:put|move|place)",
    "move": r"you (?:move|put|place)", "heat": r"you heat", "cool": r"you cool", "clean": r"you clean",
    "open": r"you open", "close": r"you close", "use": r"you (?:turn on|use|switch on)",
    "turn on": r"you (?:turn on|switch on)", "turn off": r"you (?:turn off|switch off)",
    "switch on": r"you (?:turn on|switch on)", "switch off": r"you (?:turn off|switch off)",
    "go to": r"you arrive", "slice": r"you slice",
}


def canonical(verb):
    return {"pick up": "take", "put": "move", "switch on": "turn on", "switch off": "turn off"}.get(verb, verb)


def words(text):
    return re.findall(r"[a-z]+", text.lower())


def stable_key(*parts):
    return sha256(json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def goal_roles(goal):
    tokens = words(goal)
    terms = sorted({t for t in tokens if t not in FUNCTION_WORDS and t not in MODIFIERS and len(t) > 2})
    stages = {"move"}
    if any(t in {"clean", "cool", "cold", "hot", "heat", "warm"} for t in tokens):
        stage = next(t for t in tokens if t in {"clean", "cool", "cold", "hot", "heat", "warm"})
        stages.add({"cold": "cool", "hot": "heat", "warm": "heat"}.get(stage, stage))
    if tokens and tokens[0] in {"look", "examine", "inspect"}:
        stages = {"take", "use", "turn on", "look", "examine", "inspect"}
    return terms, stages


def tool_outcome(verb, text):
    if not text:
        return "unobserved"
    if NO_EFFECT.search(text):
        return "explicit_no_effect"
    pattern = NATIVE_EFFECT.get(verb)
    if pattern and re.match(rf"^\s*{pattern}\b", text, re.I):
        return "explicit_effect"
    return "other_observation"


def evidence_profile(view, goal):
    terms, goal_verbs = goal_roles(goal)
    feat, receipts, by_role, goal_progress = set(), [], defaultdict(set), set()
    events = view["events"]
    previous = None
    for i, (aid, role, command) in enumerate(events):
        m = ACTION.match(command.strip()) if role == "assistant" else None
        if not m:
            continue
        v = m[1].lower()
        verb = canonical(v)
        rid, response = (None, "")
        if i + 1 < len(events) and events[i + 1][1] == "tool":
            rid, _, response = events[i + 1]
        status = tool_outcome(v, response)
        args = words(command[m.end():])
        feat.update((f"verb:{verb}", f"status:{verb}:{status}"))
        if args:
            feat.add(f"first_argument:{verb}:{args[0]}")
        if previous is not None:
            feat.add(f"transition:{previous}:{verb}")
        previous = verb
        joined = "".join(args)
        matches = {term for term in terms if term in args or term in joined}
        if verb in goal_verbs and matches:
            for term in sorted(matches):
                feat.add(f"goal_effect:{verb}:{term}:{status}")
                if status in {"explicit_effect", "explicit_no_effect"}:
                    by_role[verb, term].add(status)
                if status == "explicit_effect":
                    goal_progress.add((verb, term))
        if rid and status in {"explicit_effect", "explicit_no_effect"}:
            receipts.append({"action_event": aid, "response_event": rid, "action": command, "native_response": response,
                             "outcome": status, "goal_related": bool(matches and verb in goal_verbs)})
    return feat, by_role, goal_progress, receipts


def contrasts(left, right):
    _, a, p, _ = left
    _, b, q, _ = right
    opposing = sum(("explicit_effect" in a[k] and "explicit_no_effect" in b[k]) or
                   ("explicit_no_effect" in a[k] and "explicit_effect" in b[k]) for k in a.keys() & b.keys())
    return opposing, len(p | q)


def select(task, goal, supports, families):
    t = process_time_ns()
    features = {k: evidence_profile(v, goal) for k, v in supports.items()}
    profile_cost = process_time_ns() - t
    pairs = [p for p in combinations(sorted(supports), 2) if families[p[0]] != families[p[1]]]
    assert pairs
    t = process_time_ns()
    random = min(pairs, key=lambda p: stable_key("alfworld-v35-random", task, p))
    random_cost = process_time_ns() - t
    t = process_time_ns()
    coverage = {p: (len(features[p[0]][0] | features[p[1]][0]), len(features[p[0]][0] ^ features[p[1]][0])) for p in pairs}
    baseline = max(pairs, key=lambda p: coverage[p])
    coverage_cost = process_time_ns() - t
    t = process_time_ns()
    ranking = {p: contrasts(features[p[0]], features[p[1]]) for p in pairs}
    best = max(pairs, key=lambda p: (ranking[p], coverage[p]))
    candidate = best if ranking[best] > ranking[baseline] else baseline
    candidate_cost = process_time_ns() - t
    return {"random": list(random), "coverage": list(baseline), "evidence_generic": list(candidate),
            "evidence_indexed": list(candidate), "pair_count": len(pairs), "evidence_score": list(ranking[candidate]),
            "coverage_evidence_score": list(ranking[baseline]), "changed_pair": candidate != baseline}, features, {
                "feature_cpu_ns": profile_cost, "random_cpu_ns": random_cost, "coverage_cpu_ns": coverage_cost,
                "evidence_cpu_ns": candidate_cost, "selector_model_calls": 0}


def index_for(pair, features, count, field_chars):
    ordered = []
    for i, k in enumerate(pair, 1):
        found = features[k][3]
        ranked = sorted(enumerate(found), key=lambda z: (not z[1]["goal_related"], z[0]))
        ordered.append([{"history": f"historical_{i}", "action_event": r["action_event"], "response_event": r["response_event"],
                         "action": r["action"][:field_chars], "native_response": r["native_response"][:field_chars]}
                        for _, r in ranked])
    result = []
    for j in range(max(map(len, ordered), default=0)):
        for items in ordered:
            if j < len(items):
                result.append(items[j])
            if len(result) == count:
                return result
    return result
