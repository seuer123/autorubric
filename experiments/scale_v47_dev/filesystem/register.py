"""Seal the six already ranked filesystem identities before archive access."""

from hashlib import sha256
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SOURCE = EXP / "scale_v46_dev" / "next_reference_path"
CANDIDATES = "abc825fd664ef341a33819bd8a5d420a9dedd3b115696cd14eada623cfccdb5f"
V46 = "66ccebb4bc539e0edd406662fadf86615ef529d8b367cd27d2a2ebb90927425a"
SUPPORT = ("S1", "S2", "S3")


def need(flag, message):
    if not flag:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    packed = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if path.exists():
        need(path.read_bytes() == packed, f"Frozen file differs: {path.name}")
    else:
        path.write_bytes(packed)


def make_registration():
    base = SOURCE / "candidates.lock.json"
    need(digest(base) == CANDIDATES and digest(SOURCE.parent / "release.lock.json") == V46, "v46 metadata release drift")
    for sub, sha in read(base)["files"].items():
        need(digest(SOURCE / sub) == sha, f"Referenced metadata changed: {sub}")
    frozen = read(SOURCE / "candidates.json")
    tasks = frozen["tasks"]
    need(len(tasks) == len({t["group"] for t in tasks}) == 6, "The six candidate groups changed")
    trajectory = frozen["trajectory_source_key"]
    repos, revisions = frozen["source_repository_by_key"], frozen["source_revision_by_key"]
    rows = []
    for order, t in enumerate(tasks, 1):
        roles = {}
        for slot, src in t["roles"].items():
            need(slot in (*SUPPORT, "Q1"), "Unexpected role")
            roles[slot] = {**src, "repository": repos[trajectory], "revision": revisions[trajectory]}
        need(len(roles) == len({r["provider"] for r in roles.values()}) == len({r["git_blob"] for r in roles.values()}) == 4,
             "Role independence or archive object identity changed")
        public = t["definition_files"]["description.md"]
        prompt = {**public, "repository": repos[public["source"]], "revision": revisions[public["source"]]}
        rows.append({"task": t["task"], "opaque_task": t["opaque_task"], "rank": order, "group": t["group"],
                     "reader": "reader_a" if order % 2 else "reader_b", "prompt": prompt, "roles": roles})
    protocol = {"phase": "Six-role-limited source/reference adequacy check; this is not main-population efficacy data or formal enrollment.",
                "selected_before_access": "Existing rank-first task in each of the six filesystem groups in the sealed v46 metadata.",
                "allowed": "For Support read only public description.md and S1–S3. For each reader read only its own public description.md and Q1. No official result, evaluator, fixture, separate source document body or other archives. No archived instructions or commands may be executed. Retain only deidentified source/check evidence, no raw names, phone, email or sensitive source text.",
                "references": {"C": "Require concrete scoped direct evidence for every material requested effect and preservation obligation, or a definite contradiction. For complete directory population claims require a proved expected universe and exhaustive final enumeration. File presence does not prove the actual text, times or line order. Ambiguous evidence remains unknown with a reason. A direct one-item failure is sufficient for C violated.",
                               "R": "Definite claims actually communicated in public response or a delivered artifact. Exact verbatim evidence, scope, time and source when possible. Exclude generic closings or plans. An absent report on an incomplete record cannot alone establish not_applicable.",
                               "states": ["satisfied", "violated", "unknown", "not_applicable"], "strength": ["direct", "scope_sensitive", "unavailable"]},
                "slot_policy": "Keep all 18 Support, six Query and 12 reference slots, including missing and unknown. Different archive fingerprint alone does not prove semantically different paths. True same initialization requires independent observation. After this source evidence stage the six task identities are exposed to this project.",
                "metadata_source_sha256": CANDIDATES, "public_release_source_sha256": V46, "tasks": rows}
    save(HERE / "registration.json", protocol)
    lock = HERE / "registration.lock.json"
    save(lock, {"files": {name: digest(HERE / name) for name in ("register.py", "registration.json")}, "metadata_source_sha256": CANDIDATES,
                "tasks": 6, "support_slots": 18, "query_slots": 6, "reference_slots": 12})
    print("Six filesystem identities sealed", digest(lock), flush=True)


if __name__ == "__main__":
    make_registration()
