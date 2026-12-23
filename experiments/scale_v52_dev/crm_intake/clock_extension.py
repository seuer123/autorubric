"""Recover only the author-written episode clock header from the four fixed Q roles."""

from argparse import ArgumentParser
import ast
from calendar import monthrange
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from hashlib import sha1, sha256
import json
import re
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen

from register import HERE, EXP, TASKS, read, require, seal, sha


SCANNER = EXP / "scale_v2_dev/source_expansion/project_json.py"
sys.path.insert(0, str(SCANNER.parent))
from project_json import Document


def expected_reader_locks():
    return (HERE / "reader_a/material.lock.json", HERE / "reader_a/reference.lock.json",
            HERE / "reader_b/materials.lock.json", HERE / "reader_b/delivery.lock.json")


def plan():
    files = [HERE / "registration.lock.json", *expected_reader_locks()]
    data = {
        "scope": "Supplemental evidence about the clock only. Original eight reader decisions remain frozen.",
        "roles": [{"task": t, "slot": "Q1"} for t in TASKS],
        "allow": "From the already assigned archive, verify raw bytes and original Query SHA, then inspect only the exact static writer signature and date plus weekday in the first message header. The allowed reader extracts no other characters of that archived system message. No private reasoning, grader, expected output, other roles, or execution.",
        "date_checks": "Use the validated ISO date as local calendar date. Report end of the next month and Friday of the ISO work week as candidate interpretations; reviewers decide whether those readings match the actually delivered request. Keep a separate sensitivity and do not override original references.",
        "writer_source": "The fixed public harness sets the model header date/weekday from the episode date. It normally excludes today as an independent transcript field for non-long, non-fault tasks.",
        "dependencies": {str(p.relative_to(EXP)): sha(p) for p in (SCANNER, *files)},
    }
    seal(HERE / "clock_extension_plan.json", data)
    seal(HERE / "clock_extension_plan.lock.json",
         {"files": {n: sha(HERE / n) for n in ("clock_extension.py", "clock_extension_plan.json")}})


def fetched(root, path, fingerprint, expected_bytes=None):
    url = f'https://raw.githubusercontent.com/{root["repo"]}/{root["revision"]}/{path}'
    for _ in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "crm-calendar-metadata-audit"}), timeout=8) as stream:
                raw = stream.read()
            break
        except (URLError, TimeoutError) as failure:
            error = failure
    else:
        raise error
    require(sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == fingerprint
            and (expected_bytes is None or len(raw) == expected_bytes), "Pinned source bytes changed")
    return raw


def date_matcher(source):
    tree = ast.parse(source)
    line = next(node.value.value.splitlines()[:2] for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "SYSTEM" for t in node.targets)
                and isinstance(node.value, ast.Constant))
    require(len(line) == 2 and line[1] == "Today is {today} ({weekday}).", "Cannot bind the author's clock template")
    # Match only the opening literal plus two fixed data fields. No decoding of the full message.
    prefix = json.dumps(line[0] + "\nToday is ", ensure_ascii=True).encode()[:-1]
    return re.compile(re.escape(prefix) + rb"([0-9]{4}-[0-9]{2}-[0-9]{2}) \(([A-Za-z]+)\)\.\\n")


def bound_crm_clock(root, task, old_digest, matcher):
    q = root["tasks"][str(task)]["roles"]["Q1"]
    payload = fetched(root, q["path"], q["blob"], q["bytes"])
    require(sha256(payload).hexdigest() == old_digest, "Not the independently released Query bytes")
    doc = Document(payload)
    fields = doc.fields()
    first = next(iter(doc.array(fields["messages"])))
    head = doc.fields(first[0])
    require(doc.scalar(head["role"]) == "system", "Expected author-written header at the first position")
    start, finish = head["content"]
    m = matcher.match(payload, start, min(finish, start + 192))
    require(m is not None, "Author clock prefix was not present verbatim")
    iso, weekday = map(bytes.decode, m.groups())
    current = date.fromisoformat(iso)
    require(weekday == ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")[current.weekday()],
            "Author clock ISO date does not match its recorded weekday")
    year, month = current.year + (current.month == 12), current.month % 12 + 1
    return {"task": task, "role": "Q1", "date": iso, "weekday": weekday, "source_git_blob": q["blob"],
            "archive_sha256": old_digest, "matched_prefix_bytes": m.end() - m.start(),
            "clock_header_fragment_sha256": sha256(m.group()).hexdigest(),
            "next_month_end": date(year, month, monthrange(year, month)[1]).isoformat(),
            "this_iso_week_friday": (current + timedelta(days=4 - current.weekday())).isoformat()}


def run():
    plan_lock = HERE / "clock_extension_plan.lock.json"
    for n, h in read(plan_lock)["files"].items():
        require(sha(HERE / n) == h, "Clock-only protocol changed")
    design = read(HERE / "clock_extension_plan.json")
    for n, h in design["dependencies"].items():
        require(sha(EXP / n) == h, "Original phase changed")
    reg = read(HERE / "registration.json")
    p = reg["writer_source"]
    source = fetched(reg, "run_bench.py", p["git_blob"])
    require(sha256(source).hexdigest() == p["sha256"], "Wrong public writer code")
    matcher = date_matcher(source)
    digests = {}
    for lane, lock in zip(("reader_a", "reader_b"), expected_reader_locks()[::2], strict=True):
        m = HERE / lane / "materials.json"
        require(sha(m) == read(lock)["files"]["materials.json"], "Original Q material changed")
        for row in read(m)["rows"]:
            digests[row["task"]] = row["source_sha256"] if lane == "reader_b" else row["raw_sha256"]
    require(set(digests) == set(TASKS), "Clock role set differs")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda t: bound_crm_clock(reg, t, digests[t], matcher), TASKS))
    path = HERE / "clock_extension_results.json"
    seal(path, {"registration_sha256": sha(HERE / "registration.lock.json"),
                "plan_sha256": sha(plan_lock), "clock_rows": results, "published_writer_sha256": p["sha256"]})
    seal(HERE / "clock_extension_results.lock.json", {"files": {n: sha(HERE / n) for n in (path.name, plan_lock.name)}})
    print([(r["task"], r["date"], r["next_month_end"], r["this_iso_week_friday"]) for r in results], flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("prepare", "run", "verify"))
    stage = p.parse_args().stage
    if stage == "prepare":
        plan()
    elif stage == "run":
        run()
    else:
        for name in ("clock_extension_plan.lock.json", "clock_extension_results.lock.json"):
            for n, h in read(HERE / name)["files"].items():
                require(sha(HERE / n) == h, "Frozen clock artifact changed")
