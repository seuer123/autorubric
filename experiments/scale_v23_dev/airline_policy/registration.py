"""Register eight airline development tasks without reading evaluation episodes."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
OLD = EXP / "scale_v21_dev" / "airline_prospective"
SOURCE = EXP / "scale_v14_dev" / "goalshift_admission"
SEED = "autorubric-v23-airline-policy-2026-12-04"
COUNTS = {0: 3, 1: 2, 2: 3}
ARMS = ("random", "coverage", "evidence_generic", "evidence_policy")


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def put(p, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if p.exists():
        assert p.read_bytes() == data, p
    else:
        p.write_bytes(data)


def rank(row):
    return sha256(f"{SEED}:{row['task']}".encode()).hexdigest()


def main():
    previous = read(OLD / "roster.json")
    catalog_path = SOURCE / "catalog.json"
    catalog = {x["task"]: x for x in read(catalog_path)["eligible_structural_candidates"]}
    remaining = set(previous["remaining_unopened_ids"])
    chosen, seen = [], set()
    for shifts, count in COUNTS.items():
        current = []
        eligible = sorted((catalog[t] for t in remaining if catalog[t]["required_shifts"] == shifts), key=rank)
        for record in eligible:
            proxy = record["goal_sequence_sha256"]
            if proxy in seen:
                continue
            pool = record["model_heldout_pool"]
            query = record["model_heldout_query"]
            assert len(pool) == 3 and len({r["agent"] for r in [*pool, query]}) == 4
            assert len({r["user_model"] for r in [*pool, query]}) == 4
            assert {r["scene_sha256"] for r in pool} == {query["scene_sha256"]}
            seen.add(proxy)
            current.append({**record, "rank": rank(record)})
            if len(current) == count:
                break
        assert len(current) == count
        chosen.extend(current)
    ids = [r["task"] for r in chosen]
    assert len(chosen) == len(seen) == len(set(ids)) == 8
    put(HERE / "roster.json", {"selected": chosen, "seed": SEED, "remaining": sorted(remaining - set(ids)),
                               "reference_shards": {"part1": ids[::2], "part2": ids[1::2]}})
    base = read(OLD / "protocol.json")
    protocol = {
        "scope": "Eight AgentChangeBench airline task IDs not previously individually adjudicated on this branch. Select by required goal-shift strata and public goal-sequence hashes only. Distinct proxies within this sample do not certify family independence and overlap earlier development families. Development exercise, not formal test.",
        "arms": list(ARMS),
        "endpoints": base["endpoints"],
        "judge_append": base["judge_append"],
        "rule_writing": base["rule_writing"]["shared"] + " Aim for 75 to 95 whitespace-separated English words for each rule so every rule remains below the unchanged 120-word ceiling.",
        "policy_addition": " The attached indices are verified clauses from the same supplied policy, associated with native actions in the historical examples. In C retain the separate applicable prerequisites, their authority, and the distinction between assent and any prerequisite facts. Keep each condition restricted to its documented action and scope. Do not assume historical compliance. In R distinguish definite current eligibility from speculation, and use exact identity-linked evidence.",
        "policy_index": "Map exact named native actions seen in the selected two Supports to pre-indexed clauses in the supplied public policy. Retain at most three action groups, ordered by the frozen index priority. Give the matching clause IDs and fixed plain-language descriptions, never Query evidence. If there is no applicable index, the candidate receives the identical generic input.",
        "selection": "Common registered eligible Support pool expanded with all exact source admissible and deduplicated episodes from previously frozen archives. Hold out the fourth actor and simulator model; preserve their Query role. Pick two cross-model examples. Use the frozen exhaustive coverage and evidence selection algorithms from v21 plus deterministic random. One model, one query projection, one scorer instruction.",
        "reference": "Independent reading only of fixed Q, before scoring. Reuse v21 C/R definitions, distinguish documented prerequisites and actual authority from generic reasonable care. Keep alternative scope, direct/unavailable/scope sensitive, N/A, unknown. Never use benchmark reward or predictions.",
        "analysis": "Measure primary whole method, pure pair selection, policy index on exactly the same selected pair, and random versus coverage. Report matched and absolute misses, direct positives and preconditions, false penalties, abstention, valid coverage, technical missingness, costs and room to compare. Keep all eight tasks independent of observed test labels. Compare the v22 58 case and other earlier fixed controls separately as retrospective.",
        "limits": {"model": "gpt-6.2-astra", "workers": 8, "request_bytes": 160000, "rule_words": 120, "attempts": 2},
    }
    put(HERE / "protocol.json", protocol)
    paths = [Path(__file__), HERE / "roster.json", HERE / "protocol.json", OLD / "registration.lock.json",
             OLD / "roster.json", OLD / "protocol.json", catalog_path, SOURCE / "source_manifest.json"]
    put(HERE / "registration.lock.json", {str(p.relative_to(EXP)): digest(p) for p in paths})
    print( read(HERE / "roster.json")["reference_shards"], flush=True)


if __name__ == "__main__":
    main()
