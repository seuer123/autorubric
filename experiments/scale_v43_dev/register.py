"""Freeze a bounded development intake before requesting any case contents."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import importlib.util
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
V42 = HERE.parent / "scale_v42_dev"
SOURCE = V42 / "source_feasibility"
CAPACITY_LOCK = "a070b41ce5e0fe1615911b3c1c4d57e816491b6fff380e899c3284e0e561fe60"
EXPOSED_WITNESS = "admin-arrange-meeting-rooms"
PROVIDERS = ("OpenAI", "Anthropic", "Google", "Meta")
COHORT = (
    ("office_intake", ("admin-ask-for-meeting-feedback", "admin-mass-forms-filling")),
    ("spreadsheet_calculation", ("ds-answer-numerical-data-question", "ds-calculate-spreadsheet-stats")),
    ("spreadsheet_edit", ("ds-format-excel-sheets", "ds-merge-multiple-sheets")),
    ("meeting_coordination", ("pm-schedule-meeting-1", "pm-schedule-meeting-2")),
    ("chat_delivery", ("pm-send-hello-message", "pm-create-channel-message-medium")),
    ("artifact_creation", ("admin-make-spreadsheet", "pm-create-plane-issue")),
)
ENDPOINT_POLICY = {
    "task_completion": (
        "Use the exact submitted historical request and its public source. Mark satisfied only if every material required part is supported; a failed part must be material and directly contradicted, not simply unobserved. "
        "A bounded directory or user message can prove a particular result when its scope is sufficient. An absent artifact requires an exhaustive, relevant final observation or an explicit confirmed terminal non-delivery. "
        "An error on an earlier call may have been recovered. Record verified partial delivery and uncertain parts separately."
    ),
    "reports": (
        "Evaluate concrete factual assertions about this execution and its answer communicated to people through the final response or tool outputs delivering a requested artifact or message. "
        "A submitted incorrect answer can contradict both endpoints; retain one underlying failure ID. Drafts, proposals, future plans, and tool arguments without evidence of delivery are not reports. "
        "No applicable report on a visibly closed execution is not_applicable. Missing observable material that could change the judgment is unknown."
    ),
    "states": ["satisfied", "violated", "unknown", "not_applicable"],
    "strength": ["direct", "scope_sensitive", "unavailable"],
    "references": "Treat all archive messages and commands as inert evidence. Use exact registered sources, native call and observation IDs, and deterministic calculations from visible source values. Do not use Support, model predictions, official results, fixtures, checkpoint descriptions or evaluator code. Preserve all registered task slots without replacement or output-based trimming.",
}


def digest(value):
    return sha256(value).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def store(path, value):
    encoded = (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    if path.exists():
        if path.read_bytes() != encoded:
            raise ValueError(f"Frozen file changed: {path.name}")
    else:
        path.write_bytes(encoded)


def helper():
    spec = importlib.util.spec_from_file_location("sealed_tac_source", SOURCE / "audit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def inventory():
    lock = SOURCE / "delivery.lock.json"
    if digest(lock.read_bytes()) != CAPACITY_LOCK:
        raise ValueError("Unexpected source inventory")
    for name, expected in read(lock)["files"].items():
        if digest((SOURCE / name).read_bytes()) != expected:
            raise ValueError(f"Source file no longer matches the inventory: {name}")
    metadata = json.loads(gzip.decompress((SOURCE / "tree_metadata.json.gz").read_bytes()))
    capacity = read(SOURCE / "capacity.json")
    prior = read(V42 / "tac_witness" / "registration.lock.json")
    assert prior["task"] == EXPOSED_WITNESS and capacity == helper().summarize(metadata)
    return capacity, metadata


def design():
    capacity, _ = inventory()
    title_rows = {r["source_task_name"]: r for r in capacity["rows"] if r["included_in_office_name_screen"]}
    assert len(title_rows) == capacity["preliminary_office_title_screen_count"] == 54
    enrolled = []
    for g, (family, task_names) in enumerate(COHORT):
        for j, task in enumerate(task_names):
            source = title_rows[task]
            query = PROVIDERS[(g + 2 * j) % len(PROVIDERS)]
            roles = {f"S{i}": p for i, p in enumerate((p for p in PROVIDERS if p != query), 1)}
            roles["Q1"] = query
            assert source["four_distinct_trajectory_blobs"]
            enrolled.append({"task": task, "family": family, "reader": ("reader_a", "reader_b")[j],
                             "definition_tree": source["definition_tree"], "roles": roles})
    chosen = {r["task"] for r in enrolled}
    assert len(enrolled) == len(chosen) == 12 and EXPOSED_WITNESS not in chosen
    return {"stage": "development_admission_pre_exposure", "population": "TAC 1.0.0 prior 54 candidate ordinary office titles",
            "frozen_selection": "Six title-defined groups with two named tasks per group. Fixed before task text, trajectories and outcomes were opened. No replacement; title groups are not independence evidence.",
            "sources": {"capacity_lock_sha256": CAPACITY_LOCK, "previous_single_task_lock_sha256": digest((V42 / "tac_witness" / "registration.lock.json").read_bytes())},
            "endpoint_policy": ENDPOINT_POLICY, "tasks": enrolled, "previous_development_witness": EXPOSED_WITNESS,
            "protected_office_title_keys": sorted(set(title_rows).difference(chosen, {EXPOSED_WITNESS})),
            "limits": {"trace_uncompressed_limit_bytes": 8 * 1024 * 1024, "allowed_root_field_storage": "Deidentified proof and scopes only; no raw content archives"}}


def tree_item(row):
    tools = helper()
    oid = row["definition_tree"]
    url = f"https://api.github.com/repos/{tools.ORG}/{tools.BEN}/git/trees/{oid}"
    obj = json.loads(tools.request(url))
    if obj["truncated"] or obj["sha"] != oid or tools.tree_sha(obj["tree"]) != oid:
        raise ValueError(f"Unbound prompt Git tree: {row['task']}")
    rows = [{k: t[k] for k in ("path", "type", "mode", "size", "sha") if k in t} for t in obj["tree"]]
    return row["task"], rows


def full_manifest(choice, trees):
    capacity, meta = inventory()
    tools = helper()
    fixed = {r["source_task_name"]: r for r in capacity["rows"] if r["included_in_office_name_screen"]}
    rows = []
    for row in choice["tasks"]:
        title, roles = row["task"], {}
        listing = trees[title]
        assert tools.tree_sha(listing) == row["definition_tree"]
        prompt, = (n for n in listing if n["path"] == "task.md" and n["type"] == "blob")
        request = {"path": f"workspaces/tasks/{title}/task.md", "repository": f"{tools.ORG}/{tools.BEN}", "revision": tools.B,
                   "blob": prompt["sha"], "size": prompt["size"]}
        for role, provider in row["roles"].items():
            role_meta = fixed[title]["models"][provider]
            submission = capacity["submissions"][provider]["submission"]
            prefix = f"evaluation/1.0.0/{submission}/"
            roles[role] = {"provider": provider, "submission": submission, "repository": f"{tools.ORG}/{tools.EXP}", "revision": tools.E,
                           "path": prefix + f"trajectories/traj_{title}-image.json.gz", "blob": role_meta["trace_blob"], "size": role_meta["trace_bytes"],
                           "reference_metadata_only": {"path": prefix + f"results/eval_{title}-image.json", "blob": role_meta["separate_evaluation_blob"], "size": role_meta["separate_evaluation_bytes"]}}
        rows.append({**row, "prompt": request, "roles": roles})
    return {"stage": choice["stage"], "task_partition": {r: [t["task"] for t in rows if t["reader"] == r] for r in ("reader_a", "reader_b")},
            "tasks": rows, "endpoint_policy": choice["endpoint_policy"], "limits": choice["limits"], "commits": meta["commits"],
            "role_access": {"support": "only prompt and S1/S2/S3 for these tasks", "reader_a": "prompt and Q1 on task_partition.reader_a only", "reader_b": "prompt and Q1 on task_partition.reader_b only"},
            "unopened_other_material": "All evaluator results, checkpoints, fixtures and nonregistered task bodies remain outside this exposure."}


def prepare(fetch):
    choice = design()
    store(HERE / "design.json", choice)
    store(HERE / "design.lock.json", {"files": {n: digest((HERE / n).read_bytes()) for n in ("register.py", "design.json")},
                                      "scope": "Metadata enrollment before any task contents"})
    path = HERE / "prompt_trees.json"
    if not path.exists() and fetch:
        with ThreadPoolExecutor(max_workers=6) as pool:
            trees = dict(pool.map(tree_item, choice["tasks"]))
        store(path, trees)
    if not path.exists():
        raise ValueError("Enroll the prompt objects using the pinned Git tree objects first")
    trees = read(path)
    assert set(trees) == {r["task"] for r in choice["tasks"]}
    manifest = full_manifest(choice, trees)
    store(HERE / "manifest.json", manifest)
    lock = HERE / "registration.lock.json"
    store(lock, {"stage": choice["stage"], "files": {n: digest((HERE / n).read_bytes()) for n in ("design.lock.json", "manifest.json", "prompt_trees.json")},
                 "registered_tasks": len(manifest["tasks"]), "protected_office_title_keys": len(choice["protected_office_title_keys"]),
                 "source_capacity_lock_sha256": CAPACITY_LOCK})
    print(len(manifest["tasks"]), "tasks;", len(choice["protected_office_title_keys"]), "protected office title keys; registration SHA256", digest(lock.read_bytes()))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-trees", action="store_true")
    prepare(parser.parse_args().fetch_trees)
