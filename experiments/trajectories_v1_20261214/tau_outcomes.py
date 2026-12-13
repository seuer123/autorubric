"""Offline τ-bench release audit. Use python3 -IB tau_outcomes.py --write to rebuild."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
BANK = ROOT.parent / "local_14770_20261213"
REF = ROOT.parent / "reference_contrast_20261214/private/tau"
RUNS = ROOT / "private/runs"
sys.path.insert(0, str(ROOT.parents[1]))
from trajectory_pipeline import tau, protocol

MASK = re.compile(r"\[MASK_(\w+?)_[0-9a-f]{12}\]")
HIDDEN = dict(address1="personal", address2="personal", dob="personal",
              email="email", last_four="card_end")
INVALID = "Invalid action. Return one JSON object matching the available actions."
ADDRESS = {"modify_pending_order_address", "modify_user_address"}


def check(ok, label):
    if not ok:
        raise ValueError(label)


def table(name):
    raw = (BANK / "source" / name).read_bytes()
    check(sha256(raw).hexdigest() == protocol.read(BANK / "origin.json")["files_sha256"][name], name)
    return list(csv.DictReader(StringIO(raw.decode())))


def visible_match(record, replay, key=None):
    """Ignore only typed redaction placeholders in known receipt fields."""
    if isinstance(record, str) and (m := MASK.fullmatch(record)):
        return HIDDEN.get(key) == m[1] and isinstance(replay, str)
    if type(record) is not type(replay):
        return False
    if isinstance(record, dict):
        return record.keys() == replay.keys() and all(
            visible_match(v, replay[k], k) for k, v in record.items())
    if isinstance(record, list):
        return len(record) == len(replay) and all(
            visible_match(a, b) for a, b in zip(record, replay))
    return record == replay


def compare(name, masked, receipt, result, users):
    if receipt == result:
        return "exact"
    if MASK.search(receipt):
        if visible_match(json.loads(receipt.removeprefix("Tool: ")),
                         json.loads(result.removeprefix("Tool: "))):
            return "masked"
    # A redacted email can no longer match a real address. Verify only the
    # released receipt's shape and user key. This cannot verify the mapping.
    if (name == "find_user_id_by_email" and masked and result == "Tool: Error: user not found"
            and receipt.startswith("Tool: ") and receipt[6:] in users):
        return "opaque"
    return "mismatch"


def replay(args):
    source, task, job, paired, checksum = args
    os.environ["TAU_BENCH_DIR"] = source
    key, tid = job["id"], job["task_id"]
    run = protocol.read(RUNS / (key + ".json"))
    check(run.pop("sha256") == checksum == protocol.digest(run) and run["job"] == job, key)
    ref = protocol.read(REF / (tid + ".json"))
    check(ref["task_id"] == tid and ref["revision"] == tau.REVISION, tid)
    errors = len(ref["error_positions"])
    change = ref["initial_sha256"] != ref["final_sha256"]
    fragments = ref["required_reply_fragments"]
    group = "reference_error" if errors else ("state_or_reply" if change or fragments else "weak")
    main = paired and group == "state_or_reply"
    steps = run["steps"]
    turns = len(run["calls"])
    check(len(steps) == 2 * turns + 1 and steps[0]["role"] == "user" and
          steps[0]["content"].startswith("Customer: ") and "###STOP###" not in steps[0]["content"], key)
    counts = Counter()
    replies = []
    end = ""
    with tau.open_env(task, {}, lambda _: "", 0) as env:
        for a, b in zip(steps[1::2], steps[2::2]):
            check(not end and a["role"] == "assistant", key)
            value = b["content"]
            if b["role"] == "user" and value == INVALID:
                counts["invalid"] += 1
                continue
            call = protocol.action_json(a["content"])
            name = call["name"]
            if name == "respond":
                check(b["role"] == "user" and value.startswith("Customer: ") and
                      not a.get("tool_name") and set(call["arguments"]) == {"content"}, key)
                replies.append(call["arguments"]["content"])
                if "###STOP###" in value:
                    end = "customer_stop"
                continue
            check(b["role"] == "tool" and name == a["tool_name"] == b["tool_name"]
                  and protocol.digest(call["arguments"]) == protocol.digest(a["arguments"]), key)
            masked = bool(MASK.search(a["content"]))
            result, done = env.act(call)
            counts[compare(name, masked, value, result, env.data["users"])] += 1
            counts["tools"] += 1
            counts["masked_inputs"] += masked
            counts["masked_writes"] += masked and name in ADDRESS and not result.startswith("Tool: Error:")
            counts["errors"] += value.startswith("Tool: Error:")
            if done:
                check(name == "transfer_to_human_agents", key)
                end = "transfer"
        state = run["artifacts"]["database_sha256"]
        artifact_match = env.artifacts()["database_sha256"] == state
    check(counts["invalid"] == run["invalid_actions"] and
          (bool(end) == (run["status"] == "finished")), key)
    db = state == ref["final_sha256"]
    # Upstream fragment check. Exclude opaque tokens (including their digits).
    texts = [MASK.sub("\x00", s).lower().replace(",", "") for s in replies]
    missing = [f for f in fragments if not any(f.lower() in s for s in texts)]
    reply = not missing
    address_hidden = any("[MASK_postal_address_" in s for s in replies)
    # Mark an inconclusive street check only if it is the sole missing evidence.
    # A visible missing non-address fragment still fails the conjunction.
    street = r"\d+ [\w .-]+ (?:Avenue|Boulevard|Court|Drive|Lane|Road|Street|Way)"
    ambiguous = address_hidden and bool(missing) and all(
        re.fullmatch(street, f, flags=re.I) for f in missing)
    passed = bool(end) and db and reply
    problems = []
    if not end:
        problems.append("limit")
    if not db:
        problems.append("state_differs")
    if missing:
        problems.append("reply_hidden" if ambiguous else "reply_fragment_absent")
    if counts["mismatch"] or (not artifact_match and not counts["masked_writes"]):
        outcome, reason = "unknown", "replay_discrepancy"
    elif group != "state_or_reply":
        outcome, reason = "unknown", group
    elif ambiguous and db and end:
        outcome, reason = "unknown", "reply_hidden"
    else:
        outcome, reason = ("pass", "criteria_met") if passed else ("fail", "|".join(problems))
    return dict(job_id=key, task_id=tid, alias=job["alias"], role=job["role"], repeat=job["repeat"],
                paired=int(paired), main=int(main), reference_group=group, reference_errors=errors,
                expected_change=int(change), required_reply=int(bool(fragments)),
                status=run["status"], normal_end=int(bool(end)), end_reason=end or run["status"],
                transfer=int(end == "transfer"), turns=turns, tools=counts["tools"],
                invalid_actions=counts["invalid"], tool_errors=counts["errors"],
                receipt_exact=counts["exact"], receipt_masked=counts["masked"],
                receipt_opaque=counts["opaque"], receipt_mismatch=counts["mismatch"],
                masked_inputs=counts["masked_inputs"], masked_writes=counts["masked_writes"],
                artifact_match=int(artifact_match), db_match=int(db), reply_match=int(reply),
                reply_hidden=int(ambiguous), missing_fragments=len(missing),
                checks_passed=int(passed), outcome=outcome, reason=reason)


def reconcile(rows):
    legacy = table("results/detail/support.csv")
    index = {(r["task"],r["alias"],int(r["repeat"])):r for r in legacy}
    check(len(legacy) == len(index) == 1485, "legacy")
    for row in rows:
        diff = []
        if row["role"] == "support":
            old = index.pop((row["task_id"],row["alias"],row["repeat"]))
            for field, expected in old.items():
                actual = row["task_id" if field == "task" else field]
                if str(bool(actual) if expected in {"True", "False"} else actual) != expected:
                    diff.append(field)
        row["legacy_match"] = int(not diff) if row["role"] == "support" else ""
        row["legacy_diff"] = "|".join(diff)
    check(not index, "unjoined support")


def summarize(rows):
    totals = {k:sum(r[k] for r in rows) for k in (
        "normal_end","transfer","turns","tools","invalid_actions","tool_errors","receipt_exact",
        "receipt_masked","receipt_opaque","receipt_mismatch","masked_inputs","masked_writes",
        "artifact_match","db_match","reply_match","reply_hidden","checks_passed")}
    clean = [r for r in rows if r["artifact_match"] and not r["receipt_opaque"]
             and not r["receipt_mismatch"] and not r["reply_hidden"]]
    return dict(n=len(rows), **totals, outcomes=dict(Counter(r["outcome"] for r in rows)),
                opaque_episodes=sum(bool(r["receipt_opaque"]) for r in rows),
                masked_write_episodes=sum(bool(r["masked_writes"]) for r in rows),
                transfer_hits=sum(r["transfer"] and r["checks_passed"] for r in rows),
                tool_error_hits=sum(bool(r["tool_errors"]) and r["checks_passed"] for r in rows),
                state_reproduced_hits=sum(r["checks_passed"] and r["artifact_match"] for r in rows),
                state_and_visible_receipts_reproduced=len(clean),
                reproduced_hits=sum(r["checks_passed"] for r in clean),
                reasons=dict(Counter(r["reason"] for r in rows)))


def run(args):
    source = str(args.upstream.resolve())
    os.environ["TAU_BENCH_DIR"] = source
    origin = protocol.read(BANK / "origin.json")
    for p in (Path(tau.__file__),Path(protocol.__file__)):
        check(sha256(p.read_bytes()).hexdigest() == origin["upstream_collector_sha256"][p.name], p.name)
    manifest = list(tau.prepare({}))
    check(protocol.digest(manifest) == protocol.read(BANK/"source/manifests/checksums.json")
          ["tau"]["tasks_sha256"], "manifest")
    tasks = {t["id"]:t for t in manifest}
    paired = {r["task_id"]:r["paired_export"] == "1" for r in table("results/comparison/cases.csv")
              if r["domain"] == "tau"}
    with (RUNS / "index.csv").open(newline="") as f:
        checksums = {r["id"]:r["sha256"] for r in csv.DictReader(f) if r["domain"] == "tau"}
    work = []
    for job in table("results/detail/local_jobs.csv"):
        tid = job["task_id"]
        if tid in tasks:
            for k in ("seed","repeat"):
                job[k] = int(job[k])
            work.append((source, tasks[tid], job, paired[tid], checksums.pop(job["id"])))
    check(not checksums and len(work) == 1650, "job count")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = list(pool.map(replay, work, chunksize=5))
    reconcile(rows)
    query = [r for r in rows if r["role"] == "query"]
    main = [r for r in query if r["main"]]
    support = [r for r in rows if r["role"] == "support"]
    check(len(main) == 121 and len(query) == 165 and {r["alias"] for r in query} == {"q38_27b"}, "query")
    summary = dict(revision=tau.REVISION, model_calls=0, all=summarize(rows), query=summarize(query),
                   query_main=summarize(main), support=summarize(support),
                   support_main=summarize([r for r in support if r["main"]]),
                   legacy_diff=dict(Counter(k for r in support for k in r["legacy_diff"].split("|") if k)),
                   legacy_match=sum(r["legacy_match"] for r in support))
    for domain in tau.COUNTS:
        summary["query_main_" + domain] = summarize(
            [r for r in main if r["task_id"].startswith(f"tau-{domain}-")])
    for group in ("weak","reference_error","state_or_reply"):
        summary["query_" + group] = summarize([r for r in query if r["reference_group"] == group])
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    outputs = {"tau_outcomes.csv":buf.getvalue(), "tau_summary.json":json.dumps(summary,indent=2)+"\n"}
    for fn, data in outputs.items():
        if args.write:
            (ROOT / fn).write_bytes(data.encode())
        else:
            check((ROOT / fn).read_bytes() == data.encode(), fn)
    print(json.dumps(summary["query_main"]))
    print(summary["legacy_diff"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, default=Path("/tmp/auto-tau-bench-upstream"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--write", action="store_true")
    run(parser.parse_args())
