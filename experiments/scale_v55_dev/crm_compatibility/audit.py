"""Offline by default. --fetch-docs prints a projection of five pinned public metadata files."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1, sha256
from itertools import combinations
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
EXP = HERE.parent.parent
SOURCE = EXP / "scale_v51_dev/source"
INTAKE = EXP / "scale_v52_dev/crm_intake"
BLOBS = {
    "cheap-models": ("5d4ded26a80947d75ec822a9cd50ed848fbe0348", 677),
    "haiku-full": ("cc1733537db73a43d59042f9f724a1827ff3940e", 569),
    "top-models": ("8417540abf83d22b5c1270dd0d2cc684e3df2535", 894),
}
FIELDS = ("started", "finished", "models", "tasks", "runs", "max_steps", "temperature", "access", "timezone", "user_model", "max_user_turns")
SNIPPETS = {"README.md": [49,64], "run_bench.py": [20,21,233,236,237,238,239,240,243,244,249,273,274,275,278,279,281,282,283,285,333,334,335,336,337,338]}
def read(path):
    return json.loads(path.read_bytes())

def digest(data):
    return sha256(data).hexdigest()

def checked(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"Changed {path}")
    return json.loads(data)

def primary_docs(meta):
    base = f"https://raw.githubusercontent.com/{meta['repo']}/{meta['revision']}/"
    doc_paths = {f"results/{b}/meta.json": spec for b, spec in BLOBS.items()}
    doc_paths.update({k:(meta["pinned_sources"][k]["git_blob"], None) for k in SNIPPETS})
    def fetch(path):
        blob, n = doc_paths[path]
        with urlopen(Request(base + path, headers={"User-Agent":"crm-metadata-recheck"}), timeout=15) as response:
            data = response.read(40_001)
        assert len(data) <= 40_000 and (n is None or len(data) == n)
        assert sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest() == blob
        proof = {"path":path, "git_blob":blob,"bytes":len(data),"sha256":digest(data)}
        if path in SNIPPETS:
            assert proof["sha256"] == meta["pinned_sources"][path]["sha256"]
            lines = data.decode().splitlines()
            return path, {**proof, "lines":{str(i):lines[i-1] for i in SNIPPETS[path]}}
        obj = json.loads(data)
        assert set(obj) <= set(FIELDS) | {"salesforce_org", "providers_seen"}
        return path.split("/")[1], {**proof, "fields":{k:obj[k] for k in FIELDS if k in obj},
                                     "org_identity_sha256":digest(obj["salesforce_org"].encode())}
    with ThreadPoolExecutor(3) as pool:
        records = dict(pool.map(fetch, doc_paths))
    return {"source_revision":meta["revision"], "source_tree":meta["root_tree"],
            "batch":{k:records[k] for k in BLOBS}, "method":{k:records[k] for k in SNIPPETS}}

def audit():
    census_lock = checked(SOURCE / "delivery.lock.json","b4a8eeaf368938c12d0a0c5ab6968545c432d94b64b07b0761d0ef89c5c9c589")
    meta = checked(SOURCE / "metadata.json",census_lock["files"]["metadata.json"])
    local = read(HERE / "published_metadata.json")
    assert (local["source_revision"], local["source_tree"]) == (meta["revision"],meta["root_tree"])
    previous_lock = read(INTAKE / "reserve.lock.json")
    previous = checked(INTAKE / "reserve.json",previous_lock["files"]["reserve.json"])
    ids = previous["task_ids_only_possible_by_mixing_published_batches"]
    assert ids == list(range(1,19))
    batch = local["batch"]
    assert all((batch[b]["git_blob"],batch[b]["bytes"])==spec for b,spec in BLOBS.items())
    for k in SNIPPETS:
        assert local["method"][k]["sha256"] == meta["pinned_sources"][k]["sha256"]
    rows = []
    for task in ids:
        all_roles = [r for r in meta["role_index"] if r["task"] == task]
        assert all(r["bytes"] > 0 and r["run"]==1 and task in batch[r["batch"]]["fields"]["tasks"]
                   and r["model"].replace("_","/",1) in batch[r["batch"]]["fields"]["models"] for r in all_roles)
        assert all(len(set(r[k] for r in all_roles))==5 for k in ("model","blob","path"))
        counts = dict(sorted(Counter(r["batch"] for r in all_roles).items()))
        max_per_batch = max(counts.values())
        assert set(counts) == set(BLOBS) and set(counts.values()) == {1,3}
        rows.append({"task":task, "roles_available_without_assignment":sorted(all_roles,key=lambda r:r["model"]),
                     "counts_by_batch":counts, "distinct_models":len(set(r["model"] for r in all_roles)),
                     "distinct_developers":len(set(r["model"].split("_",1)[0] for r in all_roles)),
                     "query_choices_with_developer_absent_from_four_supports":sorted(r["model"] for r in all_roles
                           if sum(other["model"].split("_",1)[0] == r["model"].split("_",1)[0] for other in all_roles)==1),
                     "strict_three_support_one_query":max_per_batch>=4, "strict_four_support_one_query":max_per_batch>=5,
                     "cross_batch_models_four_support_one_query":len(all_roles)>=5, "start_state_equality":"unverified",
                     "same_delivered_goal":"unverified","incremental_compute_request":False})
    all_rows = [r for task in rows for r in task["roles_available_without_assignment"]]
    assert len(all_rows)==len(set(r["blob"] for r in all_rows))==90
    overlaps = {}
    for a,b in combinations(BLOBS,2):
        x, y = batch[a]["fields"], batch[b]["fields"]
        overlaps[f"{a} / {b}"] = max(x["started"],y["started"]) <= min(x["finished"],y["finished"])
    fields = ("access","max_steps","temperature","timezone","runs")
    return {"source_revision":meta["revision"], "fields_read":"path/role, three author batch metadata manifests, two official documentation/source excerpts; no execution or grade object",
            "eligible_same_batch_4S1Q":sum(r["strict_four_support_one_query"] for r in rows),
            "eligible_same_batch_3S1Q":sum(r["strict_three_support_one_query"] for r in rows),
            "candidate_ids_cross_batch_4S1Q":len(rows),"same_batch_model_ceiling":3,
            "distinct_nonempty_paths_git_blobs":90, "indexed_episode_payload_bytes_unopened":sum(r["bytes"] for r in all_rows),
            "per_execution_proven_identical_complete_state":0,"per_execution_proven_identical_public_request":0,
            "org_identifiers_equal":len({v["org_identity_sha256"] for v in batch.values()})==1,
            "common_batch_fields":{k:batch["top-models"]["fields"][k] for k in fields if len({batch[b]["fields"][k] for b in BLOBS})==1},
            "batch_start_local_dates":sorted({v["fields"]["started"][:10] for v in batch.values()}),
            "batch_intervals_overlap_inclusive":overlaps,
            "task_level_graded_outcomes_or_episode_fields_read":0,"roles_enrolled":0,"rows":rows}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-docs", action="store_true")
    args = parser.parse_args()
    result = primary_docs(read(SOURCE/"metadata.json")) if args.fetch_docs else audit()
    print(json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False))
