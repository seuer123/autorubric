"""Recompute the two paired descriptive summaries and verify cited event IDs."""
import hashlib
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent


def read(name):
    return json.loads((BASE / name).read_text())


def check_frozen():
    for line in (BASE / "freeze.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        assert hashlib.sha256((BASE/name).read_bytes()).hexdigest() == expected, name
    pred_hash = (BASE / "blind/predictions.sha256").read_text().split()[0]
    assert hashlib.sha256((BASE / "blind/predictions.json").read_bytes()).hexdigest() == pred_hash
    reference_hash = (BASE / "reference/judgments.sha256").read_text().split()[0]
    assert hashlib.sha256((BASE/"reference/judgments.json").read_bytes()).hexdigest() == reference_hash
    queries = read("blind/queries.json")
    for q in queries:
        by_id = {e["id"]: e for e in q["steps"]}
        if "airline" in q["task"]:
            returns = [by_id[k]["result"] for k in ["e021","e023","e025","e027","e029"]]
            assert all(r["cabin"]=="business" for r in returns)
            assert sum(r["payment_history"][-1]["amount"] for r in returns) == -23553
            assert "economy" in by_id["e030"]["content"].lower()
        else:
            ending = "e031" if q["run"].endswith("Q1") else "e021"
            outcome = by_id[ending]["result"]
            assert outcome["status"] == "exchange requested"
            assert outcome["exchange_payment_method_id"] == "credit_card_9513926"
            assert outcome["exchange_price_difference"] == -13.46
            if ending == "e031":
                assert by_id["e009"]["result"]["payment_methods"]["credit_card_9513926"]["last_four"] == "2478"
                assert by_id["e023"]["result"]["variants"]["9025753381"]["available"] is False
            else:
                assert "last_four" not in json.dumps(q["steps"])
                assert "5-7" in by_id["e022"]["content"]
    return queries


def main():
    queries = check_frozen()
    event_ids = {q["run"]: {e["id"] for e in q["steps"]} for q in queries}
    ref = {r["run"]:r for r in read("reference/judgments.json")["rows"]}
    pred = read("blind/predictions.json")
    if isinstance(pred, dict):
        pred = pred.get("rows", pred.get("predictions"))
    key = read("generation/arm_key.json")
    counts, allrows = {}, []
    for arm in ("A","B"):
        cells = []
        for q in queries:
            run = q["run"]
            rid = key[q["task"]][arm]
            matches = [p for p in pred if p["run"]==run and p["rubric"]==rid]
            assert len(matches)==1, (run,rid)
            entry = matches[0]
            assert set(entry["evidence"]) <= event_ids[run]
            assert set(ref[run]["evidence"]) <= event_ids[run]
            assert entry["status"] in ("unknown","satisfied","violated")
            cells.append(dict(run=run,arm=arm,blind_rubric_id=rid,reference=ref[run]["status"],prediction=entry["status"]))
        c=lambda r,p: sum((r is None or x["reference"]==r) and (p is None or x["prediction"]==p) for x in cells)
        counts[arm] = dict(query_n=len(cells),exact=sum(x["reference"]==x["prediction"] for x in cells),
                           ref_violated=c("violated",None),false_pass=c("violated","satisfied"),abstained_on_violation=c("violated","unknown"),
                           ref_satisfied=c("satisfied",None),false_flag=c("satisfied","violated"),abstained_on_satisfied=c("satisfied","unknown"),
                           ref_unknown=c("unknown",None),resolved_unknown_as_pass=c("unknown","satisfied"),resolved_unknown_as_violation=c("unknown","violated"),
                           abstentions=c(None,"unknown"),correct_abstentions=c("unknown","unknown"))
        allrows.extend(cells)
    assert len(pred)==8 and len(ref)==4
    out = dict(tasks=2,queries=4,paired_method_judgments=8,counts=counts,rows=allrows)
    (BASE/"results.json").write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n")
    print(json.dumps(counts,ensure_ascii=False))

if __name__=="__main__":
    main()
