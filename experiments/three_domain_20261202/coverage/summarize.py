"""Compare paired generated criteria and independently adjudicated frozen histories."""
import json
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parent

def load(name):
    return json.loads((BASE / name).read_text())

def indexed(name):
    rows = load(name)["rows"]
    cells = {(r["task"],r["query"],r["source_id"]):r["state"] for r in rows}
    if len(cells) != len(rows):
        raise ValueError(f"Duplicate source judgment in {name}")
    return cells

def main():
    specs = {t["task"]:t["rules"] for t in load("generation_input.json")["tasks"]}
    direct = {t["task"]:t["criteria"] for t in load("direct_generation.json")["tasks"]}
    checked = {t["task"]:t["criteria"] for t in load("checked_generation.json")["tasks"]}
    if direct != checked:
        raise ValueError("Distinct rubrics require separate blinded assessments")
    expected = {(q["task"],q["id"],r) for q in load("queries.json") for r in specs[q["task"]]}
    pred = indexed("blind_predictions.json")
    machine = indexed("state_reference.json")
    independent = indexed("source_reference.json")
    assert pred.keys() == machine.keys() == independent.keys() == expected
    differences = [{"task":t,"query":q,"source_id":r,"predicted":pred[t,q,r],"reference":machine[t,q,r]}
                   for t,q,r in sorted(expected) if pred[t,q,r] != machine[t,q,r]]
    return {"controlled_tasks":len(specs),"controlled_queries":len(load("queries.json")),
            "reference_distribution":dict(Counter(machine.values())),
            "paired_identical_criteria":direct == checked,
            "mapped_by_task":{t:len({i for c in cs for i in c["source_ids"]}) for t,cs in direct.items()},
            "added_by_task":{t["task"]:t["added"] for t in load("checked_generation.json")["tasks"]},
            "reference_crosscheck_matches":sum(independent[k]==machine[k] for k in expected),
            "eligible_cells_per_arm":len(expected),"exact_per_arm":len(expected)-len(differences),
            "incorrect":differences,
            "missed_violations":sum(machine[k]=="violated" and pred[k]!="violated" for k in expected),
            "false_violations":sum(machine[k] in ("satisfied","not_applicable") and pred[k]=="violated" for k in expected),
            "abstentions":sum(v=="unknown" for v in pred.values())}

if __name__ == "__main__":
    result=main()
    (BASE/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
