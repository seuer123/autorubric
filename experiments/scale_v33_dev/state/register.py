"""Seal the remaining STATE candidate identities and the first reference-admission tranche."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V19 = EXP / "scale_v19_dev" / "travel_prospective"
SRC = EXP / "scale_v17_dev" / "source_candidate"
V29 = EXP / "scale_v29_dev" / "formal_design"
V32 = EXP / "scale_v32_dev" / "state_readiness"
CAP = EXP / "scale_v19_dev" / "reserve_capacity" / "capacity.json"
FEASIBILITY = EXP / "scale_v24_dev" / "formal_feasibility" / "results.json"
SEED = "state-v33-admission-2026-12-04"
ARMS = ("random", "coverage", "evidence_generic", "evidence_scoped")
CLAUSE = ("Check each definite claim separately. Match booking component, status, currency and amount basis. Separate base fare, "
          "fees, fare differences and full totals. Distinguish quotes from committed charges. A directly contradicted claim "
          "remains a violation when another claim is unresolved.")


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def put(path, value):
    raw = (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    if path.exists():
        assert path.read_bytes() == raw, path
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def verify_lock():
    doc = read(HERE / "registration.lock.json")
    for path, checksum in doc["files_relative_experiments"].items():
        assert digest(EXP / path) == checksum, path
    return doc


def main():
    earlier = read(V32 / "readiness.json")
    for path, checksum in earlier["source_file_sha256"].items():
        assert digest(EXP / path) == checksum, path
    prior = read(CAP)["state_travel"]
    ids = {r["id"] for r in prior["remaining_ids_and_role_flags"]
           if r["common_anchors_all_10"] == 1 and r["role_ok"]["registered_8s2q_trial_disjoint_models_overlap"]}
    assert len(ids) == earlier["future_source"]["role_capacity"]["tasks"] == 20
    known = set(prior["v19_ids"]) | set(prior["pre_v19_ids"])
    assert not known.intersection(ids)
    crosscheck = read(FEASIBILITY)["capacity"]["STATE_Travel"]
    assert ids == set(crosscheck["strict_same_v19_ids_remaining"])
    metadata = {r["task"]: r for r in read(SRC / "audit.json")["tasks"]}

    def rank(task):
        return sha256(f"{SEED}:{task}".encode()).hexdigest()

    rows = []
    for task in sorted(ids, key=rank):
        src = metadata[task]
        roles = {}
        for name, members in (("support", src["support"]), ("query", src["query"])):
            roles[name] = [{"id": key, **src["roles"][key]} for key in members]
        assert [r["id"] for r in roles["support"]] == [f"{s}-{k}" for s in (48, 51) for k in (1, 2, 3, 4)]
        assert [r["id"] for r in roles["query"]] == ["48-5", "51-5"]
        assert len({r["raw_sha256"] for r in roles["support"] + roles["query"]}) == 10
        rows.append({"task": task, "rank": rank(task), "prefix": src["title_prefix"], "task_blob": src["task_blob"],
                     "fixture_blob": src["fixture_blob"], "roles": roles})
    chosen, groups = [], set()
    for row in rows:
        group = row["prefix"]
        if group not in groups:
            groups.add(group)
            chosen.append(row["task"])
        if len(chosen) == 6:
            break
    assert len(chosen) == 6
    reserve = [r["task"] for r in rows if r["task"] not in chosen]
    assert len(reserve) == 14
    roster = {"source_seed": SEED, "role_inventory_count": 20, "phase": "six prespecified source-admission cases",
              "all_candidate_tasks": rows, "released_tasks": chosen, "protected_tasks": reserve,
              "reference_shards": {"a": chosen[:3], "b": chosen[3:]}, "earlier_known_excluded": sorted(known)}
    old = read(V19 / "protocol.json")
    plan = {
        "purpose": "Prospectively register a source-admission pilot on six never-scored STATE cases. Keep fourteen metadata-only candidates for a later disjoint formal roster. Score the six as development if their blinded reference and material checks pass. Preserve the original future thresholds and do not infer confirmatory superiority from this small admission tranche.",
        "trial_roles": "Eight histories from published trials 1–4 of each of two source models; two evaluation executions from model-specific trial 5. Compare different source models within each selected pair. Agent and model identity may overlap the held-out executions; archive members and trials must be distinct.",
        "sampling_rule": "Among fixed 20 structural candidates, first occurrence per title-prefix in salted hash ordering, then first six distinct prefixes. No label-based or outcome-based substitution. Prefixes denote diversity of released templates and do not establish independent task families.",
        "reference": {**old["reference"], "published_badge": "Never read benchmark reward, hidden instruction, internal role or labels. Reader sees only pseudonymized native public trial-5 events and frozen public protocol for assigned shard. Keep an alternate reading when material and bind claims to amount basis and exact object."},
        "specification": old["specification"], "arms": ARMS, "selection_rules": old["selection_rules"],
        "generation": {"shared": old["generation"]["shared"] + " Aim for 60–75 English words per rule within the shared hard cap.",
                       "report_clause": CLAUSE, "scope": "Only the evidence-selected reports rule is appended. Activate where the selected pair contains a native travel receipt with an explicit financial amount field; hold constraints and selected pair identical. If above cap, keep the original and mark the skipped edit."},
        "scoring": old["scoring"], "limits": old["limits"],
        "admission": "On the released six, verify pinned source membership, common observable pre-write object/response and public goal consistency. Distinguish fixture identifiers from full runtime-state comparability. Record raw/visible duplication, acknowledgement/closure, playable roles, label coverage and reference denominators. No replacements or publication-level pass assertion when any prerequisite is unverified.",
        "contrast": "Same-budget strong coverage is the design baseline. Random and evidence-matched ordinary writing serve as prespecified controls. Track exact agreement, true-violation misses, false penalties on satisfied and separately on not_applicable, unknown, missing, task weighting, selected pair changes, fallback, and full workflow cost. Terminal public turn plus evidence rules determine judgments.",
        "formal_gates_unchanged": read(V29 / "protocol.json")["gates"],
    }
    put(HERE / "roster.json", roster)
    put(HERE / "protocol.json", plan)
    files = [Path(__file__), HERE / "roster.json", HERE / "protocol.json", SRC / "audit.json", SRC / "sources.json",
             SRC / "audit.py", CAP, FEASIBILITY, V32 / "readiness.json", V19 / "support.py", V19 / "protocol.json",
             V19 / "registration.lock.json", V29 / "protocol.json"]
    put(HERE / "registration.lock.json", {"files_relative_experiments": {str(p.relative_to(EXP)): digest(p) for p in files},
                                          "candidate_count": 20, "released_count": 6, "protected_count": 14})
    verify_lock()
    print(digest(HERE / "registration.lock.json"))
    for name, tasks in roster["reference_shards"].items():
        print(name, *tasks)


if __name__ == "__main__":
    main()
