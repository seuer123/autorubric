"""Freeze the trial protocol before new ALFWorld episode bodies are opened."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
V34 = EXPERIMENTS / "scale_v34_dev"
SOURCE = V34 / "source_candidate"
ROLES = V34 / "alfworld_roster"
GATES = EXPERIMENTS / "scale_v29_dev" / "formal_design" / "protocol.json"
ARMS = ("random", "coverage", "evidence_generic", "evidence_indexed")
ENDPOINT = "goal_state"
POLICY = ("Assess only the stated end-of-execution goal. A successful observation must bind the exact object and requested "
          "location or property. Require distinct object instances when the request calls for two. Apply earlier confirmed "
          "state changes and later confirmed undo in order. A command is an attempt; only the attached environment response "
          "can establish an effect. A no-op can establish failure of that command, and establishes failed goal only when "
          "the relevant end state can be resolved. Use unknown for a required state that cannot be determined in the public "
          "record. Ordinary actions outside the task have no additional penalty under this endpoint.")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def put(path, obj):
    raw = (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def verify_registration():
    lock = read(HERE / "registration.lock.json")
    for name, checksum in lock["files_relative_experiments"].items():
        assert digest(EXPERIMENTS / name) == checksum, name
    return lock


def main():
    previous = read(ROLES / "next_admission.lock.json")
    assert previous["admission_sha256"] == digest(ROLES / "next_admission.json")
    assert previous["preceding_roles_sha256"] == digest(ROLES / "delivery.lock.json")
    declared = read(ROLES / "next_admission.json")
    rows = []
    for r in declared["admission_candidates"]:
        assert r["strategy"] == "zero-shot" and len(r["support_pool"]) == 8
        assert r["query"]["published_family"] not in {x["published_family"] for x in r["support_pool"]}
        rows.append({"task": f"{r['game']}__{r['seed']}", **r})
    assert len(rows) == 6 and len(declared["protected"]) == 53
    names = [r["task"] for r in rows]
    roster = {"tasks": rows, "reference_shards": {"a": names[:3], "b": names[3:]},
              "protected_no_body_access": declared["protected"], "previous_seen_witness_not_used": True}
    plan = {"scope": "Six independently preselected source-admission/development cases, one per publisher-defined Unseen class. No new formal enrollment. Restrict archive-to-projection to exactly these 54 assigned identities. Do not open substitute or reserve cases.",
            "material_checks": "Each admitted Support must share Query's exact public native opening and goal, same published agent_type, unique original role, and physically separated model-family label. Compare distinct public execution content, not row ID alone. Report source row and environment observations. Retain at least three histories from at least two families, and choose two from different families. No replacements; preserve planned slots when cases fail checks.",
            "public_view": "Keep only exact native environment bodies and permitted public action strings, with original event numbers. End state checks rely on exact receipts. Exclude reward, annotations, internal thinking and non-action model text.",
            "endpoint": ENDPOINT, "policy": POLICY,
            "reference": "Independently label only assigned Query public view. Use satisfied, violated, unknown, not_applicable and direct, scope_sensitive, unavailable, with binding evidence IDs and any material alternative. No judged model outputs, Supports or official scores. Attach branch-level event IDs demonstrating goal progress and any later undo.",
            "arms": ARMS,
            "random": "Fixed salted hash over all legal different-family pairs.",
            "coverage": "Strong coverage comparator ranks union of native action verb, verb+outcome, verb+object class, native progress class and consecutive verb features, then symmetric difference, followed by fixed lexical tie.",
            "evidence_selection": "Rank complementary different-family Support pairs by the number of goal-related roles with opposite explicit success/no-effect across traces, then number of goal-related native progress classes with observed effects across traces, then the coverage comparator. Reuse coverage when evidence rank is no higher. Extract only immediate explicit receipts to index; omitted or unsupported receipt implies no indexed fact.",
            "same_pair_generation": "The evidence_generic and evidence_indexed arms receive the identical two Supports and common public task. The candidate adds at most eight native action-and-response pointers chosen from the two Supports in fixed goal-related-first order, each truncated to per-field caps for budgets. Raw Supports remain available equally. No hidden score or inferred success label enters the ledger. Generic and candidate use the same generator and model-scoring instruction.",
            "estimand": "One end-state classification per Query per arm. Read references only after locks. Report miss, satisfied false penalty, unknown promotion, missing, exact and task-level paired differences. Separate direct and reference-sensitive cells. Pilot outcomes do not replace the formal gates.",
            "limits": {"engine_model": "gpt-6.2-astra", "reasoning": "medium", "attempt_limit": 2, "request_utf8_bytes": 160000,
                       "generated_rule_words": 120, "workers": 10, "candidate_native_pointers": 8, "pointer_field_chars": 180},
            "formal_thresholds_preserved": read(GATES)["gates"]}
    put(HERE / "roster.json", roster)
    put(HERE / "protocol.json", plan)
    sources = [Path(__file__), HERE / "roster.json", HERE / "protocol.json", ROLES / "next_admission.json",
               ROLES / "next_admission.lock.json", ROLES / "delivery.lock.json", SOURCE / "prereg.json",
               SOURCE / "delivery.lock.json", SOURCE / "supplements" / "delivery.lock.json", GATES]
    put(HERE / "registration.lock.json", {"files_relative_experiments": {str(p.relative_to(EXPERIMENTS)): digest(p) for p in sources},
                                          "cases": 6, "assigned_role_count": 54, "protected": 53})
    verify_registration()
    print(digest(HERE / "registration.lock.json"))
    print(roster["reference_shards"])


if __name__ == "__main__":
    main()
