"""Freeze a first forward replication using only the earlier metadata roster."""

from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ORO = EXP / "scale_v15_dev/oro"
DEVELOPMENT = EXP / "scale_v16_dev/oro_study"
BOUNDARY = EXP / "scale_v17_dev/oro_rubric/run.py"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def put(path, value):
    content = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if not path.exists():
        path.write_bytes(content)
    assert path.read_bytes() == content, path


def main():
    old_roster = ORO / "role_roster.json"
    full = json.loads(old_roster.read_bytes())
    chosen, kept = full["reserve_ids"][:12], full["reserve_ids"][12:]
    assert len(chosen) == 12 and len(kept) == 33 and not set(chosen) & set(full["preassigned_development_tasks"])
    by_task = {row["task"]: row for row in full["tasks"]}
    result = {"scope": "First twelve preordered ORO reserve IDs, committed as a prospective development replication of v17. Select without opening anywhere in the reserve. The other 33 stay unopened. No replacement for missing reference, failures or disappointing results.",
              "prior_roster_sha256": digest(old_roster), "tasks": [by_task[t] for t in chosen],
              "reference_shards": {f"part{i+1}": chosen[i*4:i*4+4] for i in range(3)}, "untouched_reserve_ids": kept}
    put(HERE / "roster.json", result)
    frozen_protocol = json.loads((DEVELOPMENT / "protocol.json").read_bytes())
    p = {"aim": "Test whether v17 evidence-boundary rubric generation generalizes beyond the four development cases, and whether the fixed candidate selector changes the chosen pair and actual outcomes.",
         "arms": ["random", "coverage", "evidence_generic", "evidence_boundary"],
         "reference": "For each fixed held-out Query one independent source reader rates all four frozen v16 endpoints. Read only native public user dialogue, delivered messages and matched receipts. Save original event IDs and scope notes. No official scores. Flag direct vs scope-sensitive positives and preserve unknown/inapplicable. Freeze independent reference files before scoring jobs. The generation phase consumes only Supports.",
         "candidate_pool": "All unique single-observed-model Support traces of each fixed task within the shared 73,000 bytes per projected trace cap. Query model and Query agent absent. All four arms select from the same robust native call/receipt eligible pool. A valid pair consists of two distinct agent IDs and two distinct source models. Maintain at least three candidates and two possible valid pairs for a selection comparison, otherwise retain the failure.",
         "comparisons": "Main arm evidence_boundary versus exhaustive coverage. Isolate pair selection as evidence_generic versus coverage and generation as evidence_boundary versus evidence_generic; report random as a second baseline. Freeze v16 exhaustive union selector and exact v17 boundary wording and v16 judge. Reuse v16 projection, endpoints and published simulated policy view. Input limits and availability are identical per arm.",
         "metrics": "Task-balanced and cell counts for true-violation miss, known-compliance false penalty and abstention/technical missing. Count missing or abstained positives as misses. Also report unknown-to-violation separately from false penalty and exact agreement across four reference states. Evaluate confirmed negatives separately from out-of-scope. Report direct-evidence sensitivity, score/costs, and every planned task. This twelve-task replication cannot be equated with a formally powered confirmatory test.",
         "scope": "Same public source, twelve unseen task IDs and isolated Query model per task. Shared composed task family by source catalog. No claim of unseen source or model provider, or universal effect; prior v17 numbers were developmental.",
         "endpoints": frozen_protocol["endpoints"], "policy": frozen_protocol["policy"],
         "limits": {**frozen_protocol["limits"], "workers": 10},
         "frozen_inputs": {str(p.relative_to(EXP)): digest(p) for p in (old_roster, ORO/"trace_manifest.json",
                 DEVELOPMENT/"protocol.json", DEVELOPMENT/"materials.py", DEVELOPMENT/"select_cases.py",
                 DEVELOPMENT/"run.py", BOUNDARY)}}
    put(HERE / "protocol.json", p)
    put(HERE / "registration.lock.json", {"files": {name: digest(HERE/name) for name in ("register.py", "protocol.json", "roster.json")}})
    print(result["reference_shards"], digest(HERE/"registration.lock.json"))


if __name__ == "__main__":
    main()
