"""Re-evaluate every travel contrast on the pre-existing explicit alternates."""

from argparse import ArgumentParser
from pathlib import Path

from analyze import cell, summarize
from replay import HERE, SOURCES, lib, load, save


def freeze():
    primary = SOURCES["travel"]
    lock = primary / "reference.lock.json"
    source_files = [primary / "reference" / f"part{i}.json" for i in (1, 2)]
    lib.shared.verify(lock)
    rows = []
    for path in source_files:
        for r in load(path)["rows"]:
            alternate = r.get("alternate")
            if isinstance(alternate, dict) and alternate.get("state") in ("satisfied", "violated", "unknown", "not_applicable"):
                rows.append({"task": r["task"], "query": r["query"], "endpoint": r["endpoint"],
                             "primary": r["state"], "alternate": alternate["state"],
                             "assumption": alternate["assumption"]})
    assert len({cell(r) for r in rows}) == len(rows)
    plan = HERE / "sensitivity_plan.json"
    save(plan, {"procedure": "Include every structured alternative state in frozen v19 primary references; keep all other cells unchanged.",
                "rows": rows})
    lib.old.register0(HERE / "sensitivity_plan.lock.json", [Path(__file__), plan, lock, *source_files])
    print("explicit alternate travel references", len(rows))


def apply():
    for stage in ("comparison", "sensitivity_plan"):
        lib.shared.verify(HERE / f"{stage}.lock.json")
    comparison = load(HERE / "comparison.json")
    alternatives = {cell(row): row for row in load(HERE / "sensitivity_plan.json")["rows"]}
    groups = [(f"rubric:{name}", value["rows"], "state") for name, value in comparison["rubric"].items()]
    for name, contrast in comparison["scorer"].items():
        if name.startswith("travel:"):
            groups.extend([(f"{name}:model", contrast["model_with_ledger"]["rows"], "state"),
                           (f"{name}:reduced", contrast["reduced_ledger"]["rows"], "reduced_state")])
    result = {}
    for name, observations, state in groups:
        changed = []
        for row in observations:
            target = alternatives.get(cell(row))
            if target:
                assert row["reference"] == target["primary"]
                row = {**row, "reference": target["alternate"]}
            changed.append(row)
        result[name] = summarize(changed, "baseline", state)
        print(name, "alt miss", result[name]["before"]["miss"], result[name]["after"]["miss"],
              "alt penalty", result[name]["before"]["false_penalty"], result[name]["after"]["false_penalty"])
    output = HERE / "sensitivity.json"
    save(output, result)
    lib.old.register0(HERE / "sensitivity.lock.json", [
        output, HERE / "comparison.lock.json", HERE / "sensitivity_plan.lock.json"
    ])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=["freeze", "apply"])
    {"freeze": freeze, "apply": apply}[parser.parse_args().phase]()
