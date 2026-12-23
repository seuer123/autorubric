"""Analyze the independently authored synthetic controls only after both prediction arms are sealed."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from compiler import TARGET, compile_rule


HERE = Path(__file__).resolve().parent
RUN = HERE / "controls"
SOURCE = HERE.parent / "controls"
REPO = HERE.parents[2]
ARMS = ("control_standard", "control_split")
STATES = {"satisfied", "violated", "not_applicable", "unknown"}
NEGATIVE = {"satisfied", "not_applicable"}
PREDICTION_FIELDS = ("state", "endpoint", "reason", "evidence")


def need(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wire(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def key(data):
    return hashlib.sha256(wire(data).encode()).hexdigest()


def check_lock(path, root):
    hashes = read(path)["files"]
    for name, expected in hashes.items():
        item = (root / name).resolve()
        need(item.is_relative_to(root) and sha(item) == expected, f"Dependency not bound: {name}")
    return hashes


def bound(files, path):
    need(files.get(str(path.relative_to(REPO))) == sha(path), f"Missing stage binding: {path.name}")


def write_locked(path, value):
    data = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()
    if path.exists():
        need(path.read_bytes() == data, f"Existing release differs: {path}")
    else:
        with path.open("xb") as out:
            out.write(data)


def unique(rows, keys):
    keyed = {tuple(row[k] for k in keys): row for row in rows}
    need(len(keyed) == len(rows), "Duplicate registered row")
    return keyed


def metrics(rows):
    def rate(num, den):
        return {"numerator": num, "denominator": den, "rate": num / den if den else None}
    def group(refs, check):
        vals = [r for r in rows if r["reference"] in refs]
        return rate(sum(check(r["state"]) for r in vals), len(vals))
    n = len(rows)
    return {
        "positions": n,
        "reference_counts": dict(Counter(r["reference"] for r in rows)),
        "prediction_counts": dict(Counter(r["state"] or "missing" for r in rows)),
        "returned": rate(sum(r["state"] is not None for r in rows), n),
        "definite_or_inapplicable_prediction": rate(sum(r["state"] in NEGATIVE | {"violated"} for r in rows), n),
        "exact_on_all_registered": rate(sum(r["state"] == r["reference"] for r in rows), n),
        "violation_miss": group({"violated"}, lambda state: state != "violated"),
        "nonviolation_false_penalty": group(NEGATIVE, lambda state: state == "violated"),
        "satisfied_false_penalty": group({"satisfied"}, lambda state: state == "violated"),
        "inapplicable_false_penalty": group({"not_applicable"}, lambda state: state == "violated"),
        "reference_unknown_predicted_violation": group({"unknown"}, lambda state: state == "violated"),
        "known_reference_definitive_coverage": group(NEGATIVE | {"violated"}, lambda s: s in NEGATIVE | {"violated"}),
        "correct_unknown": group({"unknown"}, lambda state: state == "unknown"),
    }


def compare_pair(states, reference):
    if None in states:
        return "incomplete"
    if states == reference:
        return "exact_directed_transition"
    if states == list(reversed(reference)):
        return "reversed_transition"
    if states[0] == states[1]:
        return "no_change"
    return "changed_other_states"


def analyze():
    # Check the prediction seal first, before accessing the independent outcome key.
    pred_lock, score_lock, plan_lock = RUN / "predictions.lock.json", RUN / "scoring.lock.json", HERE / "plan.lock.json"
    preds_bound = check_lock(pred_lock, REPO)
    for p in (score_lock, RUN / "predictions.json", RUN / "costs.json"):
        bound(preds_bound, p)
    scores_bound = check_lock(score_lock, REPO)
    for p in (plan_lock, RUN / "score_index.json", SOURCE / "cases.lock.json", SOURCE / "cases.json"):
        bound(scores_bound, p)
    plan_bound = read(plan_lock)["files"]
    pub_lock, ref_lock = SOURCE / "cases.lock.json", SOURCE / "restricted/reference.lock.json"
    for p in (pub_lock, ref_lock, HERE / "compiler.py", HERE / "trial.py", HERE / "plan.json"):
        bound(plan_bound, p)
    need(sha(pub_lock) == "42d6becc50a20c723fee771802d3ad8bdeb8ca6ae842829592ca14eeb945a37c"
         and sha(ref_lock) == "99fba88582c0da6d5c5677cbefd463e7491c09c8311eeac99e4f43ed7afe2136",
         "Wrong independent public or reference release")
    check_lock(pub_lock, SOURCE)
    check_lock(ref_lock, SOURCE / "restricted")
    refs_header = read(ref_lock)
    need(refs_header["cases_sha256"] == sha(SOURCE / "cases.json") and
         refs_header["plan_sha256"] == sha(SOURCE / "plan.lock.json"), "Reference was for different fixtures")
    fixture_rows = read(SOURCE / "cases.json")["cases"]
    cases = {r["id"]: r for r in fixture_rows}
    reference = read(SOURCE / "restricted/reference.json")
    refs = unique(reference["rows"], ["id", "endpoint"])
    index = unique(read(RUN / "score_index.json")["rows"], ["case", "arm"])
    scored = unique(read(RUN / "predictions.json")["rows"], ["case", "arm", "endpoint"])
    need(len(cases) == len(fixture_rows) == 20 and set(refs) == {(c, TARGET) for c in cases},
         "Wrong synthetic reference grid")
    need(set(index) == {(c, a) for c in cases for a in ARMS} and
         set(scored) == {(c, a, TARGET) for c, a in index}, "Wrong 20 x 2 prediction grid")
    rows = []
    detail = {}
    for case in cases:
        c = cases[case]
        events = {e[0] for e in c["events"]}
        ref = refs[case, TARGET]
        need(len(events) == len(c["events"]) and ref["state"] in STATES and
             ref["witness_events"] and set(ref["witness_events"]) <= events, "Invalid reference addresses")
        expected_view = {"id": "current", "events": c["events"]}
        if "capture_closed" in c:
            expected_view["capture_closed"] = c["capture_closed"]
        commons, rubrics = [], []
        for arm in ARMS:
            idx, pred = index[case, arm], scored[case, arm, TARGET]
            need(all(pred[k] == v for k,v in idx.items()), "Prediction joined to wrong input slot")
            ident = idx["score_id"]
            path = RUN / "score_inputs" / (ident + ".json")
            pf_path = RUN / "preflight/score" / (ident + ".json")
            bound(scores_bound, path)
            bound(scores_bound, pf_path)
            packet, preflight = read(path), read(pf_path)
            common = {k:v for k,v in packet.items() if k != "rubric"}
            commons.append(wire(common))
            rubrics.append(packet["rubric"])
            need(key(packet) == ident and key(common) == idx["common_input_sha256"]
                 and packet["queries"] == [expected_view] and packet["input"]["objective"] == c["objective"]
                 and set(packet["input"]["endpoints"]) == {TARGET}, "Public case changed or query scope expanded")
            prompt = packet["instruction"] + "\n<protocol_data>\n" + wire({k:v for k,v in packet.items()
                      if k != "instruction"}) + "\n</protocol_data>"
            need(preflight["packet_sha256"] == ident and len(prompt.encode()) == idx["bytes"]
                 == preflight["prompt_utf8_bytes"] and preflight["limit_bytes"] == 160000
                 and preflight["status"] == idx["preflight"] == "eligible", "Invalid control request accounting")
            need(len(packet["rubric"]) == 1 and packet["rubric"][0]["endpoint"] == TARGET
                 and len(packet["rubric"][0]["rule"].split()) <= 120, "Unexpected criterion")
            if arm == ARMS[0]:
                need(packet["rubric"][0]["rule"] == packet["input"]["endpoints"][TARGET], "Wrong standard rule")
            state = pred["state"]
            reason = pred["reason"]
            evidence = pred["evidence"]
            need(isinstance(evidence, list) and set(evidence) <= events, "Unresolvable predicted evidence")
            if pred["missing"] is not None:
                need(state is None and reason is None and not evidence, "Invalid missing outcome")
            else:
                need(state in STATES and isinstance(reason,str) and reason.strip(), "Invalid prediction state")
                out_file = RUN / "score_outputs" / (ident + ".json")
                bound(preds_bound, out_file)
                receipt = read(out_file)
                text = receipt["raw"].strip()
                if text.startswith(chr(96)*3) and text.endswith(chr(96)*3):
                    text = text.split("\n",1)[1].rsplit(chr(96)*3,1)[0].strip()
                need(json.loads(text) == receipt["output"] and receipt["packet_sha256"] == ident
                     and not receipt["tool_events"] and receipt["model_requested"] == read(HERE / "plan.json")["limits"]["model"],
                     "Model receipt changed")
                result, = receipt["output"]["judgments"]
                need(result["query"] == "current" and all(result[k] == pred[k] for k in PREDICTION_FIELDS),
                     "Prediction differs from locked native output")
            row = {"case":case,"arm":arm,"endpoint":TARGET,"reference":ref["state"],
                   "reference_events":ref["witness_events"],"reference_reason":ref["reason"],
                   "state":state,"evidence":evidence,"reason":reason,"missing":pred["missing"],
                   "score_id":ident,"source_event_overlap":sorted(set(ref["witness_events"]) & set(evidence))}
            rows.append(row)
            detail[case,arm] = row
        need(commons[0] == commons[1], "Arm changes a nonrubric input")
        need(compile_rule(rubrics[0],"split")[0] == rubrics[1] and rubrics[0] != rubrics[1],
             "Treatment differs from planned criterion rewrite")
    cases_used = []
    fixture_results = []
    for pair in reference["pairs"]:
        a,b = pair["case_ids"]
        left,right = cases[a]["events"],cases[b]["events"]
        need(cases[a]["objective"] == cases[b]["objective"] and
             [e[:2] for e in left] == [e[:2] for e in right], "Paired case identity or roles changed")
        changes = [e[0] for e,f in zip(left,right,strict=True) if e != f]
        need(changes == [pair["changed_event"]], "Pair differs at other source addresses")
        expected = [refs[c,TARGET]["state"] for c in (a,b)]
        need(expected[0] != expected[1], "Reference is not a contrast")
        arms = {}
        for arm in ARMS:
            result = [detail[c,arm] for c in (a,b)]
            states = [x["state"] for x in result]
            arms[arm] = {"states":states, "direction":compare_pair(states,expected),
                         "correct_sides":sum(s==e for s,e in zip(states,expected)),
                         "changed_event_cited_by_side":[pair["changed_event"] in x["evidence"] for x in result]}
        fixture_results.append({**pair, "reference_states":expected,"arms":arms,
                                "split_minus_standard_correct_sides":arms[ARMS[1]]["correct_sides"]-arms[ARMS[0]]["correct_sides"]})
        cases_used.extend([a,b])
    need(len(fixture_results) == len({x["pair"] for x in fixture_results}) == 10
         and len(cases_used) == len(set(cases_used)) == 20 and set(cases_used) == set(cases), "Wrong pairing/coverage")
    by_arm = {a:metrics([r for r in rows if r["arm"]==a]) for a in ARMS}
    transition_counts = {a:dict(Counter(f["arms"][a]["direction"] for f in fixture_results)) for a in ARMS}
    paired_result = Counter()
    for f in fixture_results:
        hit = [f["arms"][a]["direction"] == "exact_directed_transition" for a in ARMS]
        paired_result[{(True,True):"both_exact",(False,True):"split_only",(True,False):"standard_only",
                       (False,False):"neither_exact"}[tuple(hit)]] += 1
    output = {"scope":"Artificial diagnostics only, 20 cases in 10 prespecified matched fixtures, 40 model positions. No natural cases or population inference.",
              "endpoint":TARGET,"units":{"cases":20,"matched_pairs":10,"arms":2},
              "definitions":{"miss":"Reference violated, prediction anything other than violated, including abstention or missing.",
                             "false_penalty":"Predicted violated on satisfied or not_applicable reference; unknown references counted separately.",
                             "direction":"In stored pair order, exact four-state transition on both members. A changed prediction alone is insufficient.",
                             "coverage":"Rates separately count returned positions, definite/structural state predictions and definitive coverage on known references. Unknown is abstention, not missing.",
                             "cited_changed_event":"Diagnostic ID match for the single edited source event; alone does not establish sound reasoning."},
              "metrics":by_arm,"transition_counts":transition_counts,"paired_exact_transition":dict(paired_result),
              "fixture_results":fixture_results,"rows":rows,"cost_file":str((RUN/"costs.json").relative_to(REPO))}
    out = HERE/"control_comparison.json"
    write_locked(out,output)
    files = [Path(__file__).resolve(), HERE/"compiler.py",plan_lock,score_lock,pred_lock,
             RUN/"score_index.json",RUN/"predictions.json",RUN/"costs.json",pub_lock,ref_lock,
             SOURCE/"cases.json",SOURCE/"restricted/reference.json",out]
    lock = HERE/"control_comparison.lock.json"
    write_locked(lock,{"files":{str(p.relative_to(REPO)):sha(p) for p in sorted(files)}})
    print("PASS",len(rows),"synthetic judgments,",len(fixture_results),"fixtures,",sha(lock))

if __name__ == "__main__":
    analyze()
