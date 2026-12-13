"""Offline WebArena final-answer check. No imports from the benchmark or the archive."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent / "private/runs"
REF = HERE.parents[1] / "reference_contrast_20261214"
EVALUATOR = "e23edb390c4e39b3fff97dfd456fb04f7a59a0fb1ea30a4f2fa42bcb77e00c22"
LABELS = ("pass", "fail", "truncated", "unknown")


def check(cond, tag):
    if not cond:
        raise ValueError(tag)


def pinned(path, expected):
    raw = path.read_bytes()
    check(sha256(raw).hexdigest() == expected, path.name)
    return raw.decode("utf8").splitlines()


def clean(s):
    s = s.strip()
    if s.startswith("'") and s.endswith("'") or s.startswith('"') and s.endswith('"'):
        s = s[1:-1]
    return s.lower()


def digit_token(d, text):
    """Only decide unambiguous NLTKWordTokenizer boundaries in this pinned corpus."""
    check(re.fullmatch("[0-9]", d), "single character")
    undecided = False
    for hit in re.finditer(d, text):
        left, right = text[:hit.start()], text[hit.end():]
        # Adjacent alphanumerics, a numeric date with a slash, and decimals stay joined.
        if (re.search(r"[a-z0-9]$", left) or re.match("[a-z0-9]", right)
                or re.search(r"[0-9]/$", left) or re.match(r"[/\.][0-9]", right)):
            continue
        # Digit after opening apostrophe with word boundary, bracket or currency symbol.
        # A final period here is always at end of text, avoiding Punkt sentence ambiguity.
        if (not left or left[-1].isspace() or left[-1] in "($'") and (
                not right or right[0].isspace() or right == "." or right.startswith("}")
                or re.match(r",\s", right)):
            return True
        undecided = True
    return None if undecided else False


def match(rules, answer, tokenizer=None):
    # StringEvaluator.__call__ cleans the prediction, then its comparison cleans it again.
    pred = clean(clean(answer))
    if set(rules) == {"exact_match"}:
        return pred == clean(rules["exact_match"])
    check(set(rules) == {"must_include"}, "rule")
    terms = [clean(x) for x in rules["must_include"]]
    check(terms and all(terms), "terms")
    if len(terms) == 1 and len(terms[0]) == 1:
        result = digit_token(terms[0], pred)
        if tokenizer:
            check(result == (terms[0] in tokenizer(pred)), "tokenizer mismatch")
        return result
    return all(x in pred for x in terms)


def score(r, rules, tokenizer):
    data = json.loads((RUNS / (r["id"] + ".json")).read_bytes())
    digest = data.pop("sha256")
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    check(sha256(raw).hexdigest() == digest == r["sha256"], r["id"])
    check(all(str(data["job"][k]) == r[k] for k in ("id", "task_id", "role", "repeat", "alias"))
          and data["status"] == r["status"], "job")
    action, receipt = data["steps"][-2:]
    if data["status"] == "step_limit":
        return "truncated", "step_limit"
    answer = action.get("arguments", {}).get("answer")
    if (data["status"] != "finished" or data["calls"][-1]["incomplete"]
            or not all(x.get("tool_name") == "stop" for x in (action, receipt))
            or action["role"] != "assistant" or receipt["role"] != "tool"
            or not isinstance(answer, str)):
        return "unknown", "no_stop_answer"
    if "[MASK_" in answer:
        return "unknown", "masked_answer"
    result = match(rules, answer, tokenizer)
    if result is None:
        return "unknown", "uncertain_token"
    return ("pass" if result else "fail"), "checked"


def tally(rows):
    c = Counter(x["result"] for x in rows)
    return {k: c[k] for k in LABELS}


def both(rows):
    return int({"pass", "fail"} <= {x["result"] for x in rows})


def process(tokenizer):
    tasks = csv.DictReader(pinned(REF / "web/index.csv",
        "a1254448c7fede2eec7ea5ffdab3833befb8ce13369af6bab634c7fac3e6834b"))
    cases = {t["task_id"]: t for t in tasks if t["paired"] == "1" and t["methods"] == "string_match"
             and t["text_rules"] in ("exact_match", "must_include")}
    rules = {x["task_id"]: x["eval"] for x in map(json.loads, pinned(REF / "private/web/criteria.jsonl",
        "58695a07ffce20096ba3eb1f30529a2171b3313f46a2e3081179477e1c6374b3"))}
    jobs = defaultdict(list)
    for r in csv.DictReader(pinned(RUNS / "index.csv",
            "d3153fdccf0dfcccf3a9d88485a5bf95de058f755d5c33c87432028ac01ef585")):
        if r["task_id"] in cases:
            jobs[r["task_id"]].append(r)
    samples, panels = [], []
    for key, t in cases.items():
        e = rules[key]
        check(e["eval_types"] == ["string_match"] and list(e["reference_answers"]) == [t["text_rules"]], key)
        strict = int(not t["site_variants"] and t["mixed_route_or_resume"] == "0")
        common = dict(task_id=key, strict=strict, rule=t["text_rules"])
        support, query = [], []
        for r in jobs[key]:
            result, reason = score(r, e["reference_answers"], tokenizer)
            hold = r["role"] == "query"
            row = dict(**common, sample="Q" if hold else f"S{len(support)+1}",
                       role=r["role"], multi=int(not hold and r["repeat"] == "1"),
                       repeats=int(not hold and r["alias"] == "q35_35b"),
                       status=r["status"], record_masked=int(r["masked"]), result=result, reason=reason)
            (query if hold else support).append(row)
        groups = {k: [s for s in support if s[k]] for k in ("multi", "repeats")}
        check(len(query) == 1 and len(support) == 9 and all(len(x) == 5 for x in groups.values()), key)
        samples.extend(support + query)
        panels.append(dict(**common, **tally(support), both=both(support),
                           multi_both=both(groups["multi"]), repeats_both=both(groups["repeats"]),
                           query=query[0]["result"]))
    return samples, panels


def summarize(samples, panels):
    for name, n in (("paired", 197), ("strict", 147)):
        tasks = [t for t in panels if t["strict"] or name == "paired"]
        rows = [s for s in samples if s["strict"] or name == "paired"]
        check(len(tasks) == n and len(rows) == 10*n, name)
        for pool in ("support", "multi", "repeats", "query"):
            runs = [r for r in rows if r["role"] == pool or r.get(pool)]
            covered = None if pool == "query" else sum(t["both" if pool == "support" else pool+"_both"] for t in tasks)
            yield dict(group=name, tasks=n, pool=pool, runs=len(runs),
                       finished=sum(x["status"] == "finished" for x in runs), **tally(runs),
                       masked_answer=sum(x["reason"] == "masked_answer" for x in runs), both=covered)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--evaluator", type=Path, help="check pinned source digest only")
    parser.add_argument("--check-nltk", action="store_true", help="compare with installed word_tokenize")
    parser.add_argument("--check-word", action="store_true", help="compare with NLTK word tokenizer, without Punkt")
    args = parser.parse_args()
    if args.evaluator:
        pinned(args.evaluator, EVALUATOR)
    tokenizer = None
    if args.check_nltk or args.check_word:
        from functools import partial
        from nltk.tokenize import word_tokenize
        tokenizer = partial(word_tokenize, preserve_line=not args.check_nltk)
    samples, panels = process(tokenizer)
    for name, rows in (("samples", samples), ("tasks", panels), ("summary", list(summarize(samples, panels)))):
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        path = HERE / (name + ".csv")
        if args.write:
            path.write_bytes(out.getvalue().encode())
        check(path.read_bytes() == out.getvalue().encode(), path.name)
    print(out.getvalue(), end="")


if __name__ == "__main__":
    main()
