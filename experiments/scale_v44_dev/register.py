"""Bind the already-exposed TAC cohort and role pools before model-facing intake."""

from collections import Counter
import json
from pathlib import Path

from archive_view import MAX_VIEW_BYTES, digest


HERE = Path(__file__).resolve().parent
V43 = HERE.parent / "scale_v43_dev"
SEALED_V43 = "91e990ca757db4efbcb0147f060960a6ff4de7bb7cff5ba79f1f8d649688f690"
RESCUE = "pm-create-plane-issue"
SLOTS = ("S1", "S2", "S3")


def raw(path):
    return digest(path.read_bytes())


def read(path):
    return json.loads(path.read_bytes())


def put(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError(f"Frozen registration changed: {path.name}")
    else:
        path.write_bytes(data)


def require(flag, note):
    if not flag:
        raise ValueError(note)


def check_inputs():
    release = V43 / "release.lock.json"
    require(raw(release) == SEALED_V43, "Wrong upstream admission release")
    for p, sha in read(release)["files"].items():
        require(raw(V43 / p) == sha, f"Upstream release drift: {p}")
    for name in ("delivery.lock.json", "pool_rescue/delivery.lock.json", "registration.lock.json"):
        path = V43 / name
        for p, sha in read(path)["files"].items():
            files = [q for root in (path.parent, V43.parents[1]) if (q := root / p).is_file() and raw(q) == sha]
            require(len(set(files)) == 1, f"Upstream component drift: {p}")
    return release


def public_object(row, role=None):
    obj = {k: row[k] for k in ("repository", "revision", "path", "blob", "size")}
    if role is not None:
        return {**obj, "source_role": role, "provider": row["provider"]}
    return obj


def register():
    prior = check_inputs()
    admission = read(V43 / "admission.json")
    rescue = read(V43 / "expanded_pool_against_query.json")
    extra = read(V43 / "pool_rescue" / "registration.lock.json")
    require(rescue["task"] == extra["task"] == RESCUE, "Wrong repaired case")
    new_slots = rescue["eligible_action_scope_groups"][0]["support"]
    require(new_slots == ["S1", "S3", "S4"], "Unfrozen rescue ordering")
    cohort = {r["task"]: r for r in admission["tasks"] if r["strict_structure_ready"] or r["task"] == RESCUE}
    require(len(cohort) == 8, "Wrong cohort")
    old = read(V43 / "manifest.json")
    rows = []
    for entry in old["tasks"]:
        task = entry["task"]
        if task not in cohort:
            continue
        original = new_slots if task == RESCUE else list(SLOTS)
        roles = {**entry["roles"], **(extra["roles"] if task == RESCUE else {})}
        source_map = {slot: public_object(roles[previous], previous) for slot, previous in zip(SLOTS, original, strict=True)}
        query = public_object(roles["Q1"], "Q1")
        require(len({r["provider"] for r in [query, *source_map.values()]}) == 4, "Roles share providers")
        require(len({r["blob"] for r in [query, *source_map.values()]}) == 4, "Roles share archive bytes")
        require(all(r["source_verified"] for r in cohort[task]["roles"]), "Upstream role not verified")
        rows.append({"task": task, "family": entry["family"], "prompt": public_object(entry["prompt"]), "support": source_map,
                     "query": query, "query_lane": entry["reader"].replace("reader", "query"), "separate_exposed_rescue": task == RESCUE})
    counts = Counter(r["query_lane"] for r in rows)
    require(counts == {"query_a": 3, "query_b": 5}, "Wrong digest-isolated partition")
    manifest = {"stage": "Exposed development comparison, no new formal or private data",
                "source": "TheAgentCompany 1.0.0 / OpenHands 0.14.2", "prior_release_sha256": raw(prior),
                "population": "All seven v43 structurally eligible tasks plus the separate already-exposed issue-creation case, using the first registered structural rescue group. All eight positions retained.",
                "limits": {"max_role_compact_bytes": MAX_VIEW_BYTES, "max_request_utf8_bytes": 160000, "max_rule_words": 120,
                           "model": "gpt-6.2-astra", "reasoning_effort": "medium", "attempts_per_unique_request": 2,
                           "workers": 8, "selected_supports_per_arm": 2},
                "role_scope": "Role readers may read only prompt and lane-specific archived trace objects, not official references, fixtures, evaluators or new tasks. Generators may see Support only and scorers Q1 only. Analysis joins the already sealed v43 labels after predictions freeze.",
                "tasks": rows}
    put(HERE / "registration.json", manifest)
    put(HERE / "registration.lock.json", {"files": {n: raw(HERE / n) for n in ("archive_view.py", "register.py", "registration.json")},
                                          "source_upstream_release_sha256": raw(prior), "tasks": len(rows), "role_packets": len(rows) * 4})
    print(raw(HERE / "registration.lock.json"), len(rows), dict(counts), flush=True)


if __name__ == "__main__":
    register()
