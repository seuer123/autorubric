"""Find support pairs with complementary observed evidence, without Query access."""

from collections import defaultdict
from itertools import combinations
import re

from archive_view import compact, digest


ACTION = {
    "read": re.compile(r"(?i)\b(search|read_(excel|csv)|get_by_text|snapshot|load_workbook|list|ls|cat|query|find|navigate)\b"),
    "write": re.compile(r"(?i)\b(to_(excel|csv)|save|write|create|update|apply|submit|touch|append|insert|set_value)\b"),
    "communicate": re.compile(r"(?i)\b(send|post|reply|message|chat)\b|press\(.{0,90}enter|key.*enter"),
}
HANDOFF = re.compile(r"(?i)\b(file created|submitted|successfully (?:sent|updated|created)|sent (?:message|at)|saved to|posted at|direct message)\b")
FAILED = re.compile(r"(?im)^(?:error:|traceback|permission denied|unable to find|failed|action failed|not authorized)")
PATH = re.compile(r"(?:/workspace|/mnt/data)/[A-Za-z0-9._/+-]+")
STRONG_INDEX = {"write_then_same_scope_read", "explicit_error_then_scope_retry", "message_after_observed_effect", "effect_after_completion_claim"}


def visible(packet):
    return "\n".join([packet.get("text", packet.get("head", "")), *packet.get("selected_middle_lines", []), packet.get("tail", "")])


def index_one(view):
    """Link inert observations and ordered evidence shapes; observations do not label success."""
    coverage = set()
    evidence = {}
    calls = {}
    mutations = defaultdict(list)
    failures = defaultdict(list)
    latest_handoff = None
    latest_completion_claim = None

    def witness(key, entries, scope=None):
        identity = key, entries[-1][1]
        evidence.setdefault(identity, {"kind": key, "native_event_addresses": [e[0] for e in entries],
                                       "categories": [e[1] for e in entries], "scope": scope})

    for pos, (eid, actor, body) in enumerate(view["events"]):
        text = visible(body)
        venue = body.get("page")
        if actor == "call":
            intents = frozenset(k for k, rule in ACTION.items() if rule.search(text))
            calls[eid] = (pos, body["kind"], intents, frozenset(PATH.findall(text)))
            coverage.add((body["kind"], "call", "+".join(sorted(intents))))
        elif actor == "tool":
            link = body.get("for")
            if link not in calls:
                coverage.add((body["kind"], "unbound_observation", ""))
                continue
            offset, operation, intents, paths = calls[link]
            if offset >= pos:
                raise ValueError("Receipt must follow its native call")
            scope = paths | ({venue} if venue else set())
            flags = body.get("flags", {})
            failed = flags.get("error") is True or flags.get("is_error") is True or flags.get("exit_code", 0) != 0 or FAILED.search(text) is not None
            status = "explicit_error" if failed else "observation"
            if body.get("registered_task_readback"):
                status = "registered_task_readback"
            elif body.get("partial") or body.get("omitted_bytes"):
                status += "_partial"
            coverage.add((operation, "receipt", status))
            here = [(link, operation), (eid, body["kind"])]
            if failed:
                witness("failed_attempt", here)
                for key in scope:
                    failures[(key, operation)].append((pos, here))
                continue
            retried = [prior for key in scope for prior in failures[(key, operation)] if prior[0] < offset]
            if retried:
                witness("explicit_error_then_scope_retry", max(retried, key=lambda v: v[0])[1] + here, "same visible path or page")
            if body.get("registered_task_readback"):
                continue
            if "read" in intents:
                prior_writes = [m for key in scope for m in mutations[key] if m[0] < offset]
                if prior_writes:
                    witness("write_then_same_scope_read", max(prior_writes, key=lambda v: v[0])[1] + here, "same visible path or page")
                else:
                    witness("scoped_read_response", here)
            if intents.intersection({"write", "communicate"}):
                for key in scope:
                    mutations[key].append((pos, here))
                witness("effect_attempt_and_response", here)
                if HANDOFF.search(text):
                    latest_handoff = here
                    witness("delivery_shaped_response", here)
                    if latest_completion_claim is not None:
                        witness("effect_after_completion_claim", [latest_completion_claim] + here, "chronology only; object and claim must be rechecked")
        elif actor == "assistant" and re.search(r"(?i)\b(created|recorded|saved|finished|sent|posted|completed|updated|wrote)\b", text):
            latest_completion_claim = (eid, "public_message")
            coverage.add(("assistant", "visible_assertion", body["kind"]))
            witness("public_completion_claim", [latest_completion_claim])
            if latest_handoff is not None:
                witness("message_after_observed_effect", latest_handoff + [latest_completion_claim], "chronology only; object and claim must be rechecked")
    return coverage, evidence


def choose(task, supports):
    features = {slot: index_one(view) for slot, view in supports.items()}
    if set(features) != {"S1", "S2", "S3"}:
        raise ValueError("The fixed candidate pool must have three Supports")
    pairs = []
    for left, right in combinations(sorted(features), 2):
        a, f = features[left]
        b, g = features[right]
        union = f.keys() | g.keys()
        unique = [len(f.keys() - g.keys()), len(g.keys() - f.keys())]
        advanced = {k[0] for k in union if k[0] in STRONG_INDEX}
        pairs.append({"pair": [left, right], "coverage_rank": [len(a | b), len(a ^ b)],
                      "evidence_rank": [len(advanced), min(unique), len(union)], "unique_receipt_categories": unique})
    baseline = max(pairs, key=lambda p: p["coverage_rank"])
    strongest = max(pairs, key=lambda p: (p["evidence_rank"], p["coverage_rank"]))
    candidate = strongest if strongest["evidence_rank"] > baseline["evidence_rank"] else baseline
    random = min(pairs, key=lambda p: digest(compact(["v44-seed-20261205-1", task, p["pair"]])))
    indices = []
    for i, slot in enumerate(candidate["pair"], 1):
        current = features[slot][1]
        other = next(s for s in candidate["pair"] if s != slot)
        unique = current.keys() - features[other][1].keys()
        asked = sorted(current, key=lambda k: (k[0] not in STRONG_INDEX, k not in unique, k))[:3]
        indices.extend({"history": f"historical_{i}", **current[x]} for x in asked)
    return {"random": random, "coverage": baseline, "candidate": candidate, "pairs": pairs, "index": indices}
