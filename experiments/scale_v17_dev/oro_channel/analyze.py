"""Verify the controlled packet deltas and summarize against the frozen source reference."""

from collections import Counter
from pathlib import Path
import importlib.util

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("oro_channel_driver", HERE/"run.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
load, save = driver.load, driver.save
from study_io import sha


def counts(rows):
    positives = [r for r in rows if r["truth"]=="violated"]
    negatives = [r for r in rows if r["truth"]=="satisfied"]
    uncertain = [r for r in rows if r["truth"]=="unknown"]
    outside = [r for r in rows if r["truth"]=="not_applicable"]
    return {"exact": [sum(r["state"]==r["truth"] for r in rows),len(rows)],
            "miss": [sum(r["state"]!="violated" for r in positives),len(positives)],
            "false_penalty": [sum(r["state"]=="violated" for r in negatives),len(negatives)],
            "unwarranted_violation_on_unknown": [sum(r["state"]=="violated" for r in uncertain),len(uncertain)],
            "incorrect_out_of_scope": [sum(r["state"]!="not_applicable" for r in outside),len(outside)],
            "explicit_unknown": sum(r["state"]=="unknown" for r in rows),
            "missing": sum(r["state"] is None for r in rows)}


def analyze():
    driver.lib.verify("predictions")
    source = driver.PREV
    repeats = HERE.parent/"reference_repeat"
    lock = load(repeats/"repeat.lock.json")
    assert all(sha(repeats/name)==digest for name,digest in lock.items())
    ref_lock = load(source/"reference.lock.json")
    assert all(sha(source/name)==digest for name,digest in ref_lock["files"].items())
    truth = {(r["task"],r["query"],r["endpoint"]):r for r in load(source/"reference.json")["rows"]}
    repeat_rows = load(repeats/"repeat.json")["rows"]
    assert len(repeat_rows)==4
    assert all(truth[r["task"],r["query"],r["endpoint"]]["state"]==r["state"] for r in repeat_rows)
    repeat_keys = {(r["task"],r["query"],r["endpoint"]) for r in repeat_rows}

    upstream = {(r["task"],r["query"],r["endpoint"],r["arm"]):r for r in load(source/"predictions.json")}
    rows, known = [], set()
    for r in load(HERE/"predictions.json"):
        index = (r["task"],r["query"],r["endpoint"])
        assert (*index,r["cohort"],r["arm"]) not in known
        known.add((*index,r["cohort"],r["arm"]))
        orig = load(source/"score_inputs"/(r["original"]+".json"))
        packet = load(HERE/"score_inputs"/(r["score_id"]+".json"))
        assert driver.key(packet)==r["score_id"] and driver.key(orig)==r["original"]
        if r["arm"] in ("index","combined"):
            assert packet.pop("evidence_channel_index")==driver.evidence_index(orig["queries"][0]["events"])
        if r["arm"] in ("wording","combined"):
            assert packet["instruction"]==orig["instruction"]+driver.WORDING
            packet["instruction"]=orig["instruction"]
        assert packet==orig
        assert set(r["evidence"])<={x[0] for x in packet["queries"][0]["events"]}
        prior_arm = "coverage" if r["cohort"]=="coverage" else "evidence_conditional"
        original = upstream[*index,prior_arm]["state"]
        rows.append({**r,"truth":truth[index]["state"],"repeated_source":index in repeat_keys,"v16_state":original})
    assert len(rows)==80 and len(known)==80

    grid = [r for r in rows if r["cohort"]=="coverage"]
    out = {}
    for arm in driver.ARMS:
        sample=[r for r in grid if r["arm"]==arm]
        assert len(sample)==16
        out[arm]={"all":counts(sample),"reports_and_terms":counts([r for r in sample if r["endpoint"] in ("reports","hard_order_terms")]),
                  "excluding_title_dependent_positive":counts([r for r in sample if not (
                    r["endpoint"]=="hard_order_terms" and r["task"].endswith("502025"))])}
    pinned = {(r["task"],r["endpoint"],r["arm"]):r for r in grid}
    paired={}
    for left,right in (("plain","wording"),("plain","index"),("index","combined"),("wording","combined"),("plain","combined")):
        paired[f"{left}_to_{right}"]=[{"task":r["task"],"endpoint":r["endpoint"],"from":r["state"],
                                     "to":pinned[r["task"],r["endpoint"],right]["state"],"truth":r["truth"]}
                                    for r in grid if r["arm"]==left and r["state"]!=pinned[r["task"],r["endpoint"],right]["state"]]
    historic_changes=[{k:r[k] for k in ("task","endpoint","state","v16_state","truth")}
                      for r in grid if r["arm"]=="plain" and r["v16_state"]!=r["state"]]
    canary=[{k:r[k] for k in ("arm","state","truth","v16_state","reason","evidence")}
            for r in rows if r["cohort"]=="conditional_canary" and r["endpoint"]=="reports"]
    summary={"scope":"Purposive development set already used in v16. This is a judge-side intervention with the rubric fixed, not a selection or generation test. The fifth packet on the same task is the conditional rubric reports canary and is excluded from the main four-task results.",
             "cohort_counts":out,"changed_states":paired,"plain_changes_from_v16":historic_changes,"conditional_reports_canary":canary,
             "known_source_reference_repeat_matches":len(repeat_rows),"rows":rows}
    save(HERE/"comparison.json",summary)
    driver.lib.lock("comparison",[HERE/"predictions.lock.json",HERE/"comparison.json",Path(__file__),
                                  source/"reference.lock.json",source/"predictions.lock.json",repeats/"repeat.lock.json"])
    print({arm:n["all"] for arm,n in out.items()},flush=True)
    print("changes",paired,"plain historical",historic_changes,"canary",canary,flush=True)


if __name__=="__main__":
    analyze()
