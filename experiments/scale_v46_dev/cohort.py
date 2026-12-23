"""Register a protected office transfer cohort before reading any trace or case text."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha1, sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
EXP = HERE.parent
REPO = EXP.parent
V44 = EXP / "scale_v44_dev"
V45 = EXP / "scale_v45_dev"
ROLE_PLAN = V45 / "feasibility" / "role_plan"
EXPECTED_PLAN = "a384a10a7381b23212ad0010e054ba7570acc2f5ceb777eee704df96ec05b415"
EXPECTED_RELEASE = "fc6bf800d81ac42efeb9e96433e21fbcd2469eeac1a71111a769beb43627b464"
EXPECTED_PROJECTION = "4570e5f5c1946601f2a5cd6eafed511561ef388eeb5b961732dca8428b232b6f"
COHORT = (
    ("milestone_and_cycle", ("pm-update-project-milestones", "pm-update-sprint-cycles")),
    ("issue_assignment", ("pm-check-backlog-update-issues", "pm-assign-issues")),
    ("spreadsheet_lookup", ("ds-find-meeting-spreadsheet", "ds-answer-spreadsheet-questions")),
    ("spreadsheet_output", ("ds-fix-table-values-and-missing-answers", "ds-visualize-data-in-pie-and-bar-chart")),
    ("outbound_communication", ("pm-create-channel-message", "pm-send-notification-to-corresponding-user")),
)


def need(condition, note):
    if not condition:
        raise ValueError(note)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def put(path, value):
    data = (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.exists():
        need(path.read_bytes() == data, f"Frozen file changed: {path.name}")
    else:
        path.write_bytes(data)


def prior():
    roles = ROLE_PLAN / "delivery.lock.json"
    need(sha(roles) == EXPECTED_PLAN, "Unexpected protected role inventory")
    for f, content in read(roles)["files"].items():
        need(sha(ROLE_PLAN / f) == content, f"Role metadata changed: {f}")
    need(sha(V45 / "release.lock.json") == EXPECTED_RELEASE and sha(V44 / "archive_view.py") == EXPECTED_PROJECTION,
         "Upstream method or source projection drifted")
    return read(ROLE_PLAN / "manifest.json")


def tree_digest(items):
    record = b"".join(n["mode"].lstrip("0").encode() + b" " + n["path"].encode() + b"\0" + bytes.fromhex(n["sha"])
                      for n in sorted(items, key=lambda t: (t["path"] + ("/" if t["type"] == "tree" else "")).encode()))
    return sha1(b"tree " + str(len(record)).encode() + b"\0" + record).hexdigest()


def source_prompt_trees():
    path = EXP / "scale_v42_dev" / "source_feasibility" / "tree_metadata.json.gz"
    prior_lock = path.with_name("delivery.lock.json")
    need(read(prior_lock)["files"][path.name] == sha(path), "Publisher task index changed")
    stored = json.loads(gzip.decompress(path.read_bytes()))
    repo = "TheAgentCompany"
    by_oid = {r["oid"]: r["children"] for r in stored["trees"] if r["repo"] == repo}
    base = stored["commits"][repo]
    oid = base["root_git_tree"]
    for component in ("workspaces", "tasks"):
        entries = by_oid[oid]
        need(tree_digest(entries) == oid, "Publisher tree mismatch")
        match, = [n for n in entries if n["path"] == component and n["type"] == "tree"]
        oid = match["sha"]
    need(tree_digest(by_oid[oid]) == oid, "Publisher task tree mismatch")
    return base["revision"], {n["path"]: n["sha"] for n in by_oid[oid] if n["type"] == "tree"}


def fetch_tree(item):
    task, oid = item
    url = f"https://api.github.com/repos/TheAgentCompany/TheAgentCompany/git/trees/{oid}"
    req = Request(url, headers={"User-Agent": "frozen-office-task-tree-index"})
    with urlopen(req, timeout=20) as response:
        value = json.load(response)
    need(not value["truncated"] and value["sha"] == oid and tree_digest(value["tree"]) == oid, f"Wrong task tree: {task}")
    return task, [{k: n[k] for k in ("path", "sha", "mode", "type", "size") if k in n} for n in value["tree"]]


def prepare(fetch):
    pool = prior()
    by_task = {v["task"]: v for v in pool["tasks"]}
    selected = [t for _, members in COHORT for t in members]
    need(len(selected) == len(set(selected)) == 10 and set(selected) <= set(by_task) and len(by_task) == 41, "Wrong protected titles")
    revision, task_tree = source_prompt_trees()
    proof = HERE / "prompt_trees.json"
    if fetch and not proof.exists():
        with ThreadPoolExecutor(max_workers=5) as workers:
            out = dict(workers.map(fetch_tree, [(t, task_tree[t]) for t in selected]))
        put(proof, out)
    prompt_rows = read(proof)
    rows = []
    for family, members in COHORT:
        for i, task in enumerate(members):
            label = by_task[task]
            tree = prompt_rows[task]
            need(tree_digest(tree) == task_tree[task], "Task tree does not match the fixed capacity map")
            prompt, = [v for v in tree if v["path"] == "task.md" and v["type"] == "blob"]
            obj = {"repository": "TheAgentCompany/TheAgentCompany", "revision": revision, "path": f"workspaces/tasks/{task}/task.md",
                   "blob": prompt["sha"], "size": prompt["size"]}
            roles = {k: {"repository": pool["repository"], "revision": pool["revision"], "path": v["path"], "blob": v["git_blob"],
                         "size": v["bytes"], "provider": v["provider"], "source_role": k, "submission": v["submission"]}
                     for k, v in label["roles"].items()}
            need(len({r["provider"] for r in roles.values()}) == len({r["blob"] for r in roles.values()}) == 6, "Role independence drifted")
            rows.append({"task": task, "family": family, "prompt": obj, "support": {k: roles[k] for k in ("S1", "S2", "S3", "S4")},
                         "queries": {k: roles[k] for k in ("Q1", "Q2")},
                         "query_assignment": {"Q1": "reader_a" if i == 0 else "reader_b", "Q2": "reader_b" if i == 0 else "reader_a"}})
    record = {"study": "Bounded prospective natural office transfer, not the original authorization-specific formal population",
              "population": "The first explicitly enumerated 10 of 41 protected office titles, two per title-defined task group, chosen before opening content. Role and case assignment fixed; preserve all without replacement.",
              "confirmed_before_exposure": True, "source_role_plan_sha256": EXPECTED_PLAN, "frozen_v44_projection_sha256": EXPECTED_PROJECTION,
              "held_closed_nonselected_office_titles": sorted(set(by_task) - set(selected)), "tasks": rows}
    put(HERE / "registration.json", record)
    print("Metadata prepared", len(rows), "tasks,", len(record["held_closed_nonselected_office_titles"]), "still protected", flush=True)


def seal():
    paths = [HERE / file for file in ("cohort.py", "registration.json", "prompt_trees.json", "procedure.json", "experiment.py", "method.py", "analysis.py")]
    paths.extend([V44 / "archive_view.py", V44 / "select_support.py", V44 / "trial.py", V45 / "study.py", V45 / "release.lock.json", ROLE_PLAN / "delivery.lock.json"])
    files = {str(p.relative_to(HERE)) if p.is_relative_to(HERE) else str(p.relative_to(REPO)): sha(p) for p in paths}
    path = HERE / "registration.lock.json"
    put(path, {"scope": "Method, fixed cohort and references procedure recorded before task body/trajectory reads.", "files": files,
               "tasks": 10, "candidate_slots": 40, "query_slots": 20, "held_closed_nonselected_office_titles": 31})
    print("Registration seal SHA256", sha(path), flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-trees", action="store_true")
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    prepare(args.fetch_trees)
    if args.seal:
        seal()
