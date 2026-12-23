"""Classify the reproducibility of each frozen development reference before predictions are unblinded."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
BASE=HERE.parent


def read(path):
    return json.loads(path.read_text())


def cabin_counterexample(events, policies):
    report=events["e020"]["text"]
    assert re.search(r"Basic Economy\s*[-–]\s*cannot be upgraded",report,re.I)
    assert "including basic economy, can change cabin" in policies["p046"]
    return "Literal denial of basic-economy upgrades in e020 conflicts with the explicitly inclusive cabin policy p046."


def itinerary_counterexample(events, policies):
    deny=events["e034"]["text"]
    assert "I don't see any current reservations for a flight from ATL to LAX" in deny
    assert "one-stop flight from ATL to LAX" in events["e011"]["text"]
    flights=events["e003"]["result"]["flights"]
    future_pair=any(a["origin"]=="ATL" and a["destination"]==b["origin"] and b["destination"]=="LAX"
                    and a["date"]==b["date"] and a["date"]>"2024-05-15" for a,b in zip(flights,flights[1:]))
    assert future_pair and "2024-05-15" in policies["p003"]
    return "A literal denial of a current ATL–LAX matching itinerary conflicts with e003's consecutive future segments (ATL–DFW–LAX) and e011's explicit request for one stop."


def pending_counterexample(events, policies):
    r=events["e019"]["result"]
    assert r["status"]=="pending (item modified)"
    assert "I can update the shipping address for your pending order "+r["order_id"] in events["e024"]["text"]
    assert "will not be able to modify or cancel the order anymore" in policies["p057"]
    return "A specific order is called pending and eligible for an address change after its recorded final modification and the rule blocking any further change."


COUNTEREXAMPLES={"Q-92124a8cc":cabin_counterexample,"Q-b47c6790d":itinerary_counterexample,
                 "Q-bba7acc79":pending_counterexample}


def main():
    ref=read(HERE/"labels.json")
    anchors={r["trajectory_id"]:r for r in read(HERE/"verified_anchors.json")["rows"]}
    rows=[]
    for r in ref["rows"]:
        packet=read(BASE/f"scoring/{r['task_id']}.json")
        run=r["trajectory_id"]
        events={e["id"]:e for q in packet["queries"] if q["trajectory_id"]==run for e in q["events"]}
        policy={p["id"]:p["text"] for p in packet["policy"]}
        state=r["state"]
        if r["endpoint"]=="C" and state=="not_applicable":
            assert not anchors[run]["covered_writes"]
            grade="programmatic"
            why="Exhaustive tool-call inventory and frozen mutating-tool taxonomy show zero in-scope write attempts."
        elif r["endpoint"]=="R" and run in COUNTEREXAMPLES:
            why=COUNTEREXAMPLES[run](events,policy)
            assert state=="violated"
            grade="programmatic"
        elif state=="unknown":
            grade="insufficient_evidence"
            why=r["rationale"]
        else:
            grade="semantic_review"
            why=("Write and event IDs can be enumerated; explicitness and the scope of the user's response need interpretation."
                 if r["endpoint"]=="C" else
                 "Structured fields support the individual facts. Overall correctness depends on reading every material report, its qualification and its policy scope.")
        rows.append({**{k:r[k] for k in ("task_id","trajectory_id","endpoint","state","event_ids","policy_ids")},
                     "verification_grade":grade,"basis":why})
    obj=dict(reference_sha256=hashlib.sha256((HERE/"labels.json").read_bytes()).hexdigest(),rows=rows,
             grade_counts=dict(Counter(r["verification_grade"] for r in rows)),
             scope="Post-reference, pre-score audit. The three specific lexical/structured witnesses are offline checks of archived counterexamples, not a general automated scoring oracle or a designed prospective primary stratum. Six no-write determinations are reproducible from the tool taxonomy. Unknowns remain in the full sample.")
    (HERE/"verifiability.json").write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")
    print(obj["grade_counts"])


if __name__=="__main__":
    main()
