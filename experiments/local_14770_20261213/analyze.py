"""Recompute descriptive results from the published ledger, without model calls."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from io import StringIO
from math import comb
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "source"
RESULTS = SOURCE / "results"
N = {"tau": 165, "coding": 500, "web": 812}
CONTROL = "q35_35b"


def require(condition, where):
    if not condition:
        raise ValueError(f"Inconsistent data: {where}")


def read(path):
    return json.loads(path.read_bytes())


def table(path):
    with (RESULTS / path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def indexed(path, field):
    rows = table(path)
    data = {r[field]: r for r in rows}
    require(len(rows) == len(data), path)
    return data


def digest(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def verify():
    provenance = read(ROOT / "origin.json")
    for name, checksum in provenance["files_sha256"].items():
        require(sha256((SOURCE / name).read_bytes()).hexdigest() == checksum, name)
    plan = read(SOURCE / "trajectory_pipeline/experiment.json")
    local = read(SOURCE / "experiment.local.json")
    manifests = read(SOURCE / "manifests/checksums.json")
    code = provenance["upstream_collector_sha256"]
    studies = {}
    for domain in N:
        files = ("protocol.py", "client.py", "collector.py", "__main__.py", domain + ".py")
        studies[domain] = digest(dict(plan=plan, domain=domain, code={n: code[n] for n in files},
                                      manifest=manifests[domain]["tasks_sha256"]))
    plan["models"].pop("gemini")
    require(plan == local, "local-only plan")
    cases = indexed("comparison/cases.csv", "task_id")
    matched = indexed("comparison/matched.csv", "task_id")
    jobs = indexed("detail/local_jobs.csv", "id")
    require(Counter(c["domain"] for c in cases.values()) == N, "domains")
    require(len(jobs) == 10 * len(cases), "jobs")
    require(set(matched) == {t for t, c in cases.items() if c["paired_export"] == "1"}, "pairs")
    for task, c in cases.items():
        d, i = c["domain"], int(c["index"])
        require(0 <= i < N[d] and c["records"] == "10" and c["all_ten"] == "1", task)
        require((task in matched) == (c["multi"] == c["repeats"] == "exported"), task)
        for alias, spec in local["models"].items():
            for trial in range(1, spec.get("repeats", 1) + 1):
                key = f"{d}-{i:04}-{alias}-{trial}"
                seed = int(digest([local["seed"], task, trial])[:8], 16) % (2**31)
                expected = dict(id=key, task_id=task, study=studies[d], alias=alias, model=spec["model"],
                                role=spec["role"], repeat=str(trial), seed=str(seed))
                require(jobs.pop(key, None) == expected, key)
        if task in matched:
            row = matched[task]
            require(row["query_job_id"] == f"{d}-{i:04}-q38_27b-1", task)
            for field, arm in (("multi", "multi"), ("repeats", CONTROL)):
                path = f"local-panels/{d}/{arm}/visible/{d}-{i:04}.json"
                require(row[field + "_path"] == path, path)
    require(not jobs, "unmatched jobs")
    return cases


def coverage(cases):
    output = []
    history = read(ROOT / "prior_use.json")
    used = {t for source in history if source["scope"] == "used" for t in source["tasks"]}
    require(used <= cases.keys(), "prior task IDs")
    for domain in (*N, "all"):
        group = [c for c in cases.values() if domain in ("all", c["domain"])]
        paired = [c for c in group if c["paired_export"] == "1"]
        review = {j for c in group for arm in ("multi", "repeats")
                  for j in c[arm + "_review"].split("|") if j}
        output.append(dict(domain=domain, tasks=len(group), runs=10 * len(group),
                           multi=sum(c["multi"] == "exported" for c in group),
                           repeats=sum(c["repeats"] == "exported" for c in group),
                           paired=len(paired), paired_pct=round(100 * len(paired) / len(group), 4),
                           paired_site_variants=sum(bool(c["site_variants"]) for c in paired),
                           distinct_review_jobs=len(review),
                           prior_used=sum(c["task_id"] in used for c in group),
                           prior_used_paired=sum(c["task_id"] in used for c in paired)))
    return output


def tau_groups(cases):
    """Join diagnostic flags after defining the two candidate panels by model and repeat."""
    expected = {t for t, c in cases.items() if c["domain"] == "tau"}
    ref = indexed("detail/reference_review.csv", "task")
    scores = defaultdict(dict)
    support = read(SOURCE / "experiment.local.json")["models"]
    valid = {(a, j) for a, m in support.items() if m["role"] == "support"
             for j in range(1, m.get("repeats", 1) + 1)}
    for row in table("detail/support.csv"):
        task = row["task"]
        key = row["alias"], int(row["repeat"])
        require(key in valid and key not in scores[task], (task, key))
        hit = row["status"] == "finished" and row["db_match"] == row["reply_match"] == "True"
        require(str(hit) == row["checks_passed"], task)
        require(row["reference_errors"] == ref[task]["reference_tool_errors"], task)
        scores[task][key] = hit
    require(set(scores) == set(ref) == expected, "tau task IDs")
    groups = defaultdict(list)
    for task, attempts in sorted(scores.items()):
        require(set(attempts) == valid, task)
        multi = sum(v for (alias, j), v in attempts.items() if j == 1)
        repeat = sum(v for (alias, j), v in attempts.items() if alias == CONTROL)
        paired = cases[task]["paired_export"] == "1"
        clean = int(ref[task]["reference_tool_errors"]) == 0
        for name, keep in (("all", True), ("paired", paired), ("no_reference_error", clean),
                           ("paired_no_reference_error", paired and clean),
                           ("airline", task.startswith("tau-airline-")),
                           ("retail", task.startswith("tau-retail-"))):
            if keep:
                groups[name].append((multi, repeat, attempts[CONTROL, 1]))
    return groups


def paired_tests(groups):
    output = []
    for name, sample in groups.items():
        for label, test in (("any_pass", lambda h: h > 0), ("mixed", lambda h: 0 < h < 5)):
            cells = Counter((test(a), test(b)) for a, b, _ in sample)
            left, right = cells[True, False], cells[False, True]
            discordant = left + right
            tail = sum(comb(discordant, j) for j in range(min(left, right) + 1))
            p = min(1, 2 * tail / 2**discordant)
            output.append(dict(subset=name, metric=label, tasks=len(sample),
                               multi=left + cells[True, True], repeats=right + cells[True, True],
                               multi_only=left, repeats_only=right,
                               delta_pp=round(100 * (left - right) / len(sample), 4),
                               exact_two_sided=round(p, 7)))
    return output


def budgets(groups):
    # Average uniformly over all size-k subsets within each task, then across tasks.
    output = []
    for name, sample in groups.items():
        for k in range(1, 6):
            total = len(sample) * comb(5, k)
            for label, i in (("multi", 0), ("repeats", 1)):
                all_fail = sum(comb(5 - pair[i], k) for pair in sample)
                all_pass = sum(comb(pair[i], k) for pair in sample)
                output.append(dict(subset=name, tasks=len(sample), k=k, panel=label,
                                   any_pass_pct=round(100 * (total - all_fail) / total, 4),
                                   mixed_pct=round(100 * (total - all_fail - all_pass) / total, 4)))
    return output


def pool_selection(groups):
    """Use only model identity to define the sampling distribution for the nine candidates."""
    def mixed(n, h, k):
        return comb(n, k) - comb(h, k) - comb(n - h, k)

    output = []
    for name, sample in groups.items():
        for k in range(1, 6):
            uniform = stratified = 0
            for m, r, shared in sample:
                # Four models have one run each. The other model has five.
                other = m - shared
                uniform += mixed(9, other + r, k)
                # Draw one of the five repeats first, then k of the five models.
                stratified += r * mixed(5, other + 1, k) + (5 - r) * mixed(5, other, k)
            u = 100 * uniform / (len(sample) * comb(9, k))
            s = 100 * stratified / (len(sample) * 5 * comb(5, k))
            output.append(dict(subset=name, tasks=len(sample), k=k,
                               uniform_mixed_pct=round(u, 4), distinct_models_mixed_pct=round(s, 4),
                               delta_pp=round(s - u, 4)))
    return output


def render(rows):
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate only the derived CSVs")
    args = parser.parse_args()
    cases = verify()
    groups = tau_groups(cases)
    outputs = {"coverage": coverage(cases), "tau_paired": paired_tests(groups),
               "tau_budget": budgets(groups), "tau_nine_pool": pool_selection(groups)}
    for name, rows in outputs.items():
        path = ROOT / "analysis" / (name + ".csv")
        data = render(rows)
        if args.write:
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        else:
            require(path.read_bytes() == data, path.name)
    print(outputs["coverage"][-1])
    for r in outputs["tau_paired"]:
        if r["subset"] == "paired_no_reference_error":
            print(r)


if __name__ == "__main__":
    main()
