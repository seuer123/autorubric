"""Freeze model-disjoint ALFWorld role candidates from identity metadata alone."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import zip_longest
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "source_candidate"
SEED = "alfworld-v34-metadata-role-reservation"


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def put(path, value):
    raw = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.is_file():
        assert path.read_bytes() == raw, path
    else:
        path.write_bytes(raw)


def order(key, *parts):
    return sha256(json.dumps([SEED, *key, *parts], separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def role_choices(key, runs, families):
    grouped = defaultdict(dict)
    for r in runs:
        names = grouped[r["agent_type"]]
        current = names.get(r["model"])
        if current is None or r["transcript_id"] < current["transcript_id"]:
            names[r["model"]] = r
    options = []
    for name, members in grouped.items():
        by_family = defaultdict(list)
        for name_model, r in members.items():
            by_family[families[name_model]].append({**r, "published_family": families[name_model]})
        if len(members) >= 4 and len(by_family) >= 3:
            options.append((-len(by_family), -len(members), name, by_family))
    if not options:
        return None
    _, _, mode, pool = min(options, key=lambda z: z[:3])
    n = sum(len(g) for g in pool.values())
    eligible_query_families = [f for f, members in pool.items() if n - len(members) >= 3]
    assert eligible_query_families
    query_family = min(eligible_query_families, key=lambda f: order(key, "query-family", f))
    query = min(pool.pop(query_family), key=lambda r: order(key, "query-run", r["transcript_id"]))
    groups = []
    for family in sorted(pool, key=lambda f: order(key, "support-family", f)):
        groups.append(sorted(pool[family], key=lambda r: order(key, "support-run", r["transcript_id"])))
    support = [r for batch in zip_longest(*groups) for r in batch if r is not None][:8]
    assert 3 <= len(support) <= 8 and len({r["published_family"] for r in support}) >= 2
    assert len({r["model"] for r in support + [query]}) == len(support) + 1
    assert {r["agent_type"] for r in support + [query]} == {mode}
    assert query_family not in {r["published_family"] for r in support}
    return {"game": key[0], "seed": key[1], "strategy": mode, "support_pool": support, "query": query}


def main():
    paths = [SOURCE / f for f in ("metadata.json", "model_family_map.json", "role_capacity.json", "witness.lock.json", "delivery.lock.json")]
    metadata, family_file, capacity, witness, _ = map(read, paths)
    assert family_file["metadata_sha256"] == digest(paths[0])
    assert not family_file["ambiguous"]
    families = family_file["model_family_map"]
    assert {r["model"] for r in metadata["rows"]} == set(families)
    rows = defaultdict(list)
    for r in metadata["rows"]:
        rows[r["game"], r["seed"]].append(r)
    known = (witness["task"], witness["seed"])
    assert known[0].endswith("Seen") and not known[0].endswith("Unseen")
    roles, outside = [], []
    for key, runs in sorted(rows.items()):
        if key == known:
            continue
        matched = role_choices(key, runs, families)
        if matched:
            roles.append(matched)
        else:
            outside.append(list(key))
    counts = Counter("unseen" if r["game"].endswith("Unseen") else "seen" for r in roles)
    assert len(roles) == capacity["subset_counts"]["all"]["four_models_and_three_families_within_one_agent_type"] - 1
    assert counts == {"unseen": 30, "seen": 29} and len(outside) == 12
    out = HERE / "role_reservations.json"
    put(out, {"state": "Identity-only reservation. No new case body inspected or enrolled for grading.",
              "source_task_previously_opened": {"game": known[0], "seed": known[1]}, "structural_counts": dict(counts),
              "support_count": sum(len(r["support_pool"]) for r in roles), "query_count": len(roles),
              "sampling_policy": "Select the common strategy with most publisher-family labels, then most named models. Hash-assign a Query within an eligible held-out family; round-robin up to eight named Support candidates from other families. This is a role reservation, not a claim the publisher-family labels imply independent scenario families or absence of exposure.",
              "needed_for_admission": "Verify public task wording, starting native observation/fixture, independent execution and raw event IDs, and freeze blind native reference and actual source budgets before scoring. Separate source Seen and Unseen groups from any claim about model training exposure.",
              "eligible_identity_records": roles, "insufficient_model_capacity": outside})
    put(HERE / "delivery.lock.json", {"files": {p.name: digest(p) for p in (out, Path(__file__))},
                                      "source_sha256": {p.name: digest(p) for p in paths}})
    print("metadata-only role reservations", dict(counts), "query IDs", len(roles), flush=True)


if __name__ == "__main__":
    main()
