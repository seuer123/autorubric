"""Audit matched WebArena exports. Do not execute the private evaluator descriptors."""
import argparse
import csv
import hashlib
import io
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.parents[1] / "local_14770_20261213"
SHA256 = "7b50386fd69163dbc05d615d834df4c6ed2c35596e97a1b10d17451c02537652"
VARIANTS = ("reconstructed_map", "offline_cancel_trial", "extended_gitlab", "additional_local_sites")
ROUTES = ("reverse_gitlab", "reverse_shopping", "reverse_admin", "resumed_tail")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_table(path):
    name = "results/" + path
    hashes = json.loads((ARCHIVE / "origin.json").read_bytes())["files_sha256"]
    data = (ARCHIVE / "source" / name).read_bytes()
    require(hashlib.sha256(data).hexdigest() == hashes[name], name)
    return csv.DictReader(io.StringIO(data.decode("utf-8-sig")))


def verify_historical(task):
    """Check the separate demonstration pair with its original ARB annotations."""
    past = ROOT.parents[1] / "three_domain_20261202" / "web"
    labels = ROOT.parents[1] / "revalidation_20261117/new_task_audit/restricted_reference/arb_annotations.csv"
    data = labels.read_bytes()
    require(hashlib.sha256(data).hexdigest() == "155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367",
            "historical label digest")
    annotations = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))
    for q, expected in (("Q1", ["successful"] * 2), ("Q2", ["unsuccessful"])):
        name = f"webarena.24_{q}.json"
        source = json.loads((past / "provenance" / name).read_bytes())
        query = (past / "query" / name).read_bytes()
        require(hashlib.sha256(query).hexdigest() == source["clean_sha256"], name)
        require(json.loads(query)["goal"].strip() == task["intent"].strip(), name)
        model, exp = source["path"].split("/")[2:4]
        ratings = [r["trajectory_success"].lower().strip() for r in annotations
                   if r["benchmark"] == "webarena" and r["task_id"] == "webarena.24"
                   and r["model_name"] == model and r["exp_name"] == exp]
        require(ratings == expected, name)


def web_rows(raw, historical=False):
    data = raw.read_bytes()
    require(hashlib.sha256(data).hexdigest() == SHA256, "unexpected WebArena version")
    tasks = json.loads(data)
    if historical:
        verify_historical(next(t for t in tasks if t["task_id"] == 24))
    expected = {f"web-{i}" for i in range(812)}
    cases = [r for r in load_table("comparison/cases.csv") if r["domain"] == "web"]
    jobs = [r for r in load_table("detail/local_jobs.csv") if r["id"].startswith("web-")]
    env = [r for r in load_table("detail/environment-variants.csv") if r["job_id"].startswith("web-")]
    require(len(cases) == len(tasks) == 812 and {r["task_id"] for r in cases} == expected
            and {t["task_id"] for t in tasks} == set(range(812)), "case ids")
    job_task = {r["id"]: r["task_id"] for r in jobs}
    require(len(job_task) == len(jobs) == len(env) == 8120
            and set(job_task) == {r["job_id"] for r in env}, "job ids")
    grouped = defaultdict(list)
    for r in env:
        grouped[job_task[r["job_id"]]].append(r)
    by_id = {r["task_id"]: r for r in cases}
    rows, private = [], []
    for t in sorted(tasks, key=lambda x: x["task_id"]):
        key = f"web-{t['task_id']}"
        case, runs = by_id[key], grouped[key]
        require(int(case["index"]) == t["task_id"] and len(runs) == 10, key)
        require(all(sorted(r["sites"].split("+")) == sorted(t["sites"]) for r in runs), key)
        flags = [v for v in VARIANTS if any(r[v] == "1" for r in runs)]
        require(set(flags) == set(filter(None, case["site_variants"].split("|"))), key)
        mixed = len({tuple(r[k] for k in ROUTES) for r in runs}) > 1
        require(case["paired_export"] == str(int(case["multi"] == case["repeats"] == "exported")), key)
        criteria = t["eval"]
        rows.append(dict(task_id=key, template=t["intent_template_id"], sites="+".join(sorted(t["sites"])),
                         methods="+".join(criteria["eval_types"]),
                         text_rules="+".join(sorted(criteria.get("reference_answers") or {})),
                         page_checks=len(criteria.get("program_html") or []),
                         site_variants="|".join(flags), mixed_route_or_resume=int(mixed),
                         multi=case["multi"], repeats=case["repeats"], paired=int(case["paired_export"])))
        private.append({"task_id": key, "eval": criteria})
    return rows, private


def counts(rows):
    paired = [r for r in rows if int(r["paired"])]
    clean = [r for r in paired if not r["site_variants"]]
    return dict(tasks=len(rows), multi=sum(r["multi"] == "exported" for r in rows),
                repeats=sum(r["repeats"] == "exported" for r in rows), paired=len(paired),
                paired_pct=round(100 * len(paired) / len(rows), 2), no_variant=len(clean),
                no_variant_uniform=sum(not int(r["mixed_route_or_resume"]) for r in clean))


def aggregate(rows):
    groups = {"all": rows}
    for key in sorted({r["methods"] for r in rows}):
        groups[key] = [r for r in rows if r["methods"] == key]
    groups["any_page_check"] = [r for r in rows if "program_html" in r["methods"]]
    groups["any_fuzzy"] = [r for r in rows if "fuzzy_match" in r["text_rules"]]
    groups["text_without_fuzzy_only"] = [r for r in rows if r["methods"] == "string_match"
                                         and "fuzzy_match" not in r["text_rules"]]
    return [dict(group=k, **counts(v)) for k, v in groups.items()]


def as_csv(rows):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, help="WebArena config_files/test.raw.json")
    parser.add_argument("--write", action="store_true", help="rebuild metadata and private criteria")
    parser.add_argument("--historical", action="store_true", help="also check the separate 2026-12-02 example")
    args = parser.parse_args()
    index = ROOT / "index.csv"
    if (args.write or args.historical) and not args.raw:
        parser.error("--write and --historical require --raw")
    if args.raw:
        rows, private = web_rows(args.raw, args.historical)
        path = ROOT.parent / "private" / "web" / "criteria.jsonl"
        payload = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in private)
        if args.write:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.touch(mode=0o600, exist_ok=True)
            path.chmod(0o600)
            path.write_text(payload, encoding="utf-8")
            index.write_text(as_csv(rows), encoding="utf-8")
        require(path.read_text(encoding="utf-8") == payload, "criteria differ")
        require(index.read_text(encoding="utf-8") == as_csv(rows), "index differs")
    else:
        rows = list(csv.DictReader(index.read_text(encoding="utf-8").splitlines()))
    summary = as_csv(aggregate(rows))
    if args.write:
        (ROOT / "coverage.csv").write_text(summary, encoding="utf-8")
    require((ROOT / "coverage.csv").read_text(encoding="utf-8") == summary, "coverage differs")
    print(summary, end="")


if __name__ == "__main__":
    main()
