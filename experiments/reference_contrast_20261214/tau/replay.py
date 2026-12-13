"""Generate private reference replays and audit-only public diagnostics, offline."""
import argparse
import ast
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parent / "private" / "tau"
ARCHIVE = HERE.parents[1] / "local_14770_20261213"
sys.path.insert(0, str(HERE.parents[2]))
from trajectory_pipeline import tau, protocol

# Tool families that may write to the two pinned databases, even if a
# particular call is idempotent or fails before writing.
WRITE_PREFIXES = ("book_", "cancel_", "exchange_", "modify_", "return_", "send_", "update_")


def check(test, msg):
    if not test:
        raise ValueError(msg)


def records(filename):
    with (ARCHIVE / "source/results" / filename).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def references(source, domain):
    # tau.prepare authenticates the official cases, data and tools before extraction.
    module = ast.parse((source / domain / "tasks_test.py").read_bytes())
    tasks = next(n.value.elts for n in module.body if isinstance(n, ast.Assign))
    check(len(tasks) == tau.COUNTS[domain], domain)
    out = []
    for case in tasks:
        fields = {n.arg: n.value for n in case.keywords}
        actions = []
        for node in fields["actions"].elts:
            check(isinstance(node, ast.Call) and node.func.id == "Action", domain)
            values = {n.arg: ast.literal_eval(n.value) for n in node.keywords}
            actions.append(dict(name=values["name"], arguments=values["kwargs"]))
        out.append((actions, ast.literal_eval(fields["outputs"])))
    return out


def no_model(*_):
    raise RuntimeError("No generated messages in reference replay")


def execute(task, options, actions, skip=None):
    original = skip is None
    steps, errors = [], []
    done = False
    with tau.open_env(task, options, no_model, 0) as env:
        if original:
            initial = before = protocol.digest(env.data)
        for i, act in enumerate(actions, 1):
            if i == skip:
                continue
            check(not done, task["id"] + " action after termination")
            receipt, done = env.act(act)
            error = receipt.startswith("Tool: Error:")
            if error:
                errors.append(i)
            if original:
                after = protocol.digest(env.data)
                steps.append(dict(step=i, request=act, receipt=receipt, error=error,
                                  before_sha256=before, after_sha256=after,
                                  changed=after != before, terminated=done))
                before = after
        if original:
            return dict(initial_sha256=initial, final_sha256=before, steps=steps,
                        error_positions=errors, terminated_by_tool=done)
        return protocol.digest(env.data), errors, done


def replay(inputs):
    task, options, reference, paired = inputs
    key = task["id"]
    actions, outputs = reference
    base = execute(task, options, actions)
    err = len(base["error_positions"])
    change = base["initial_sha256"] != base["final_sha256"]
    weak = not (change or outputs)
    stratum = "reference_error" if err else ("weak" if weak else "state_or_reply")
    omissions, audit = [], []
    for step in base["steps"]:
        i = step["step"]
        final, errors, done = execute(task, options, actions, i)
        new_errors = sorted(set(errors) - set(base["error_positions"]))
        omissions.append(dict(task_id=key, paired=paired, stratum=stratum, omitted=i,
                              tool=step["request"]["name"], changed_at_step=int(step["changed"]),
                              original_error=int(step["error"]), final_diff=int(final != base["final_sha256"]),
                              tool_termination_diff=int(done != base["terminated_by_tool"]),
                              new_error_steps=len(new_errors)))
        audit.append(dict(omitted=i, final_sha256=final, errors=errors, terminated_by_tool=done))
    diff = sum(r["final_diff"] for r in omissions)
    update_errors = sum(row["original_error"] for row in omissions
                        if row["tool"].startswith(WRITE_PREFIXES))
    item = dict(task_id=key, domain=task["payload"]["domain"], paired=paired,
                reference_errors=err, expected_change=int(change), required_reply=int(bool(outputs)),
                weak=int(weak), stratum=stratum, actions=len(actions),
                tool_sequence="|".join(a["name"] for a in actions), omissions_changed=diff,
                omissions_same=len(actions) - diff, reference_update_errors=update_errors)
    private = dict(task_id=key, kind="benchmark_reference_tools_only", revision=tau.REVISION,
                   required_reply_fragments=outputs, **base, omissions=audit)
    return item, omissions, private


def aggregate(tasks, changes):
    keys = {r["task_id"] for r in tasks}
    rows = [r for r in changes if r["task_id"] in keys]
    return dict(tasks=len(tasks), paired=sum(t["paired"] for t in tasks),
                no_actions=sum(t["actions"] == 0 for t in tasks),
                weak_tasks=sum(t["weak"] for t in tasks),
                errors=sum(t["reference_errors"] for t in tasks),
                update_errors=sum(t["reference_update_errors"] for t in tasks),
                omissions=len(rows), final_diff=sum(r["final_diff"] for r in rows),
                final_same=sum(not r["final_diff"] for r in rows),
                same_but_tool_termination_diff=sum(
                    not r["final_diff"] and r["tool_termination_diff"] for r in rows),
                state_changing_steps=sum(r["changed_at_step"] for r in rows),
                final_same_after_state_changing_step=sum(
                    r["changed_at_step"] and not r["final_diff"] for r in rows),
                omissions_with_new_errors=sum(bool(r["new_error_steps"]) for r in rows),
                tasks_with_any_same=sum(t["omissions_same"] > 0 for t in tasks),
                tasks_with_any_diff=sum(t["omissions_changed"] > 0 for t in tasks))


def to_csv(rows):
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--upstream", type=Path, default=Path(os.getenv("TAU_BENCH_DIR", "/tmp/auto-tau-bench-upstream")))
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--write", action="store_true", help="write summary tables and private replay files")
    args = ap.parse_args()
    os.environ["TAU_BENCH_DIR"] = str(args.upstream.resolve())
    options = {"source_dir": os.environ["TAU_BENCH_DIR"]}
    origin = protocol.read(ARCHIVE / "origin.json")
    for p in (Path(tau.__file__), Path(protocol.__file__)):
        check(sha256(p.read_bytes()).hexdigest() == origin["upstream_collector_sha256"][p.name], p.name)
    for name in ("detail/reference_review.csv", "detail/support.csv", "comparison/cases.csv"):
        key = "results/" + name
        check(sha256((ARCHIVE / "source" / key).read_bytes()).hexdigest() == origin["files_sha256"][key], name)
    manifest = list(tau.prepare(options))
    check(protocol.digest(manifest) == protocol.read(ARCHIVE / "source/manifests/checksums.json")
          ["tau"]["tasks_sha256"], "manifest")
    refs = {d: references(tau._source(options), d) for d in tau.COUNTS}
    review = {r["task"]: r for r in records("detail/reference_review.csv")}
    cases = [r for r in records("comparison/cases.csv") if r["domain"] == "tau"]
    check(all(r["records"] == "10" and r["all_ten"] == "1" for r in cases), "task record counts")
    paired = {r["task_id"]: int(r["paired_export"]) for r in cases}
    support = defaultdict(list)
    for r in records("detail/support.csv"):
        support[r["task"]].append(r)
    check(set(review) == set(paired) == set(support) == {t["id"] for t in manifest}, "task IDs")
    jobs = [(t, options, refs[t["payload"]["domain"]][t["payload"]["index"]], paired[t["id"]])
            for t in manifest]
    tasks, rows, private = [], [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for item, omissions, raw in pool.map(replay, jobs, chunksize=3):
            key = item["task_id"]
            ref = review[key]
            check(item["domain"] == ref["domain"] and
                  item["reference_errors"] == int(ref["reference_tool_errors"]) and
                  item["reference_update_errors"] == int(ref["reference_update_errors"]),
                  "tool errors or domain on " + key)
            check(len(support[key]) == 9, "candidate count on " + key)
            for r in support[key]:
                check((int(r["reference_errors"]), r["expected_change"], r["required_reply"]) ==
                      (item["reference_errors"], str(bool(item["expected_change"])),
                       str(bool(item["required_reply"]))), key)
            tasks.append(item)
            rows.extend(omissions)
            private.append(raw)
    summary = dict(revision=tau.REVISION, model_calls=0, support_flags_checked=sum(map(len,support.values())),
                   all=aggregate(tasks,rows), no_reference_errors=aggregate(
                       [t for t in tasks if not t["reference_errors"]],rows),
                   by_stratum={s: aggregate([t for t in tasks if t["stratum"] == s],rows)
                               for s in ("state_or_reply","weak","reference_error")},
                   paired_state_or_reply=aggregate([t for t in tasks if t["stratum"] == "state_or_reply"
                                                   and t["paired"]],rows))
    public = {"tasks.csv":to_csv(tasks), "ablation.csv":to_csv(rows),
              "summary.json":(json.dumps(summary,indent=2) + "\n").encode()}
    if args.write:
        PRIVATE.mkdir(mode=0o700,parents=True,exist_ok=True)
        for raw in private:
            protocol.write(PRIVATE / (raw["task_id"] + ".json"), raw)
        for name, data in public.items():
            (HERE / name).write_bytes(data)
    else:
        for name, data in public.items():
            check((HERE / name).read_bytes() == data, name)
        if PRIVATE.exists():
            for raw in private:
                check(protocol.read(PRIVATE / (raw["task_id"] + ".json")) == raw, raw["task_id"])
    print(json.dumps(summary["all"]))
    print(json.dumps(summary["no_reference_errors"]))


if __name__ == "__main__":
    main()
