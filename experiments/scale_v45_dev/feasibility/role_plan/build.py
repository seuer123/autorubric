"""Bind the six fixed model representatives using only previously sealed Git directory metadata."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[2]
V42 = EXPERIMENTS / "scale_v42_dev/source_feasibility"
V43 = EXPERIMENTS / "scale_v43_dev"
CAP = V43 / "pool_capacity"
MODELS = ("nova-pro-v1:0", "sonnet-20241022", "gemini-1.5-pro", "llama-3.3-70b",
          "gpt-4o-2024-08-06", "qwen2.5-72b")
SLOTS = ("Q1", "Q2", "S1", "S2", "S3", "S4")
SEED = "TAC-V45-office-role-plan-v1|"
REVISION = "f9b1e9411fcb554e76509a0e1bc8fe7f8b0e69d6"
PRIOR = "a070b41ce5e0fe1615911b3c1c4d57e816491b6fff380e899c3284e0e561fe60"
POOL = "a5881613b5d05162ceb2fd37cee3a2c50f2aee87fdb2b09aa65fdb85ec26e9be"
REG = "cb1b0bb6c1a8eb61e2ea8b44e459aa1ceacf78ebafc80c0a536efd01db94a3b4"

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha_text(text):
    return digest(text.encode())

def checked(path, expected):
    data = path.read_bytes()
    assert digest(data) == expected, path
    return data

def find(entries, key, value, kind):
    matches = [r for r in entries if r[key] == value and r["type"] == kind]
    assert len(matches) == 1, (key, value, kind)
    return matches[0]

def build():
    prior = json.loads(checked(V42 / "delivery.lock.json", PRIOR))["files"]
    capacity = json.loads(checked(CAP / "delivery.lock.json", POOL))["files"]
    registration = json.loads(checked(V43 / "registration.lock.json", REG))["files"]
    dlock = json.loads(checked(V43 / "design.lock.json", registration["design.lock.json"]))["files"]
    design = json.loads(checked(V43 / "design.json", dlock["design.json"]))
    cap = json.loads(checked(CAP / "capacity.json", capacity["capacity.json"]))
    pack = json.loads(gzip.decompress(checked(CAP / "git_tree_metadata.json.gz", capacity["git_tree_metadata.json.gz"])))
    prior_tree = json.loads(gzip.decompress(checked(V42 / "tree_metadata.json.gz", prior["tree_metadata.json.gz"])))
    assert cap["source_commit"] == pack["revision"] == REVISION == prior_tree["commits"]["experiments"]["revision"]
    assert pack["repo"] == "TheAgentCompany/experiments" and pack["prior_lock_sha256"] == PRIOR
    assert cap["registration_sha256"] == pack["registration_sha256"] == REG
    scope = design["protected_office_title_keys"]
    protected = {r["opaque_task_sha256"] for r in cap["task_rows"] if r["protected_office"]}
    assert len(scope) == len(set(scope)) == 41 and {sha_text(t) for t in scope} == protected
    # Resolve only the publisher root, evaluation, and 1.0.0 directories in the v42 tree.
    index = {r["oid"]: r for r in prior_tree["trees"] if r["repo"] == "experiments"}
    oid = prior_tree["commits"]["experiments"]["root_git_tree"]
    for name in ("evaluation", "1.0.0"):
        oid = find(index[oid]["children"], "path", name, "tree")["sha"]
    version_children = index[oid]["children"]
    locations = {}
    for model in MODELS:
        spec = cap["models"][model]
        submission = cap["submission_prefix"] + model
        assert find(version_children, "path", submission, "tree")["sha"] == spec["submission_tree"]
        tree = find(pack["trees"][spec["submission_tree"]], "name_digest", sha_text("trajectories"), "tree")["sha"]
        assert tree == spec["trajectory_tree"]
        locations[model] = {"provider": spec["developer_group"], "submission": submission,
                            "submission_tree": spec["submission_tree"], "trajectory_tree": tree}
    assert len({m["provider"] for m in locations.values()}) == 6
    rows = []
    balance = {slot: Counter() for slot in SLOTS}
    pairs = Counter()
    all_roles = []
    for i, task in enumerate(sorted(scope, key=lambda t: (sha_text(SEED + t), t))):
        q2_offset = 1 + (i // 6) % 5
        offsets = [0, q2_offset] + [o for o in range(1, 6) if o != q2_offset]
        filename = "traj_" + task + "-image.json.gz"
        roles = {}
        for slot, offset in zip(SLOTS, offsets):
            model = MODELS[(i + offset) % 6]
            where = locations[model]
            entry = find(pack["trees"][where["trajectory_tree"]], "name_digest", sha_text(filename), "blob")
            assert entry["size"] > 0 and len(bytes.fromhex(entry["sha"])) == 20
            role = {"provider": where["provider"], "model": model, "submission": where["submission"],
                    "path": f'evaluation/1.0.0/{where["submission"]}/trajectories/{filename}',
                    "git_blob": entry["sha"], "bytes": entry["size"]}
            roles[slot] = role
            all_roles.append(role)
            balance[slot][role["provider"]] += 1
        assert len({r["git_blob"] for r in roles.values()}) == len({r["provider"] for r in roles.values()}) == 6
        pairs[(roles["Q1"]["provider"], roles["Q2"]["provider"])] += 1
        rows.append({"rank": i + 1, "task": task, "task_sha256": sha_text(task),
                     "order_sha256": sha_text(SEED + task), "roles": roles})
    assert len({r["path"] for r in all_roles}) == len(all_roles) == 246
    assert len(pairs) == 30 and set(pairs.values()) == {1, 2}
    assert all(set(count.values()) == {6, 7} and len(count) == 6 for count in balance.values())
    report = {"tasks": len(rows), "support_role_paths": 164, "query_role_paths": 82,
              "unique_git_blobs": len({r["git_blob"] for r in all_roles}), "six_distinct_blobs_and_developers_within_task": len(rows),
              "compressed_bytes_across_planned_roles": sum(r["bytes"] for r in all_roles),
              "archive_body_bytes_read": 0, "official_results_read": 0, "formal_enrollments": 0,
              "independence_and_reference_confirmed_tasks": None, "role_counts_by_provider": balance,
              "ordered_query_provider_pair_counts": [[a,b,n] for (a,b),n in sorted(pairs.items())],
              "unordered_query_provider_pair_count": len({tuple(sorted(pair)) for pair in pairs})}
    manifest = {"stage": "metadata-only candidate role budget", "repository": pack["repo"], "revision": REVISION,
                "input_lock_sha256": {"v42_publisher": PRIOR, "v43_capacity": POOL, "v43_registration": REG},
                "model_ring": MODELS, "models": locations, "task_order_sha256_prefix": SEED, "tasks": rows}
    return {"manifest.json": manifest, "verification.json": report}

def encode(obj):
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    verify = parser.parse_args().verify
    def emit(name, data):
        path = HERE / name
        if verify or path.exists():
            assert path.read_bytes() == data, path
        else:
            path.write_bytes(data)
    for filename, obj in build().items():
        emit(filename, encode(obj))
    names = ("build.py", "README.md", "manifest.json", "verification.json")
    emit("delivery.lock.json", encode({"files": {n: digest((HERE / n).read_bytes()) for n in names}}))
    print("41 tasks; 164 Support and 82 Query paths; verified offline.", digest((HERE/"delivery.lock.json").read_bytes()))

if __name__ == "__main__":
    main()
