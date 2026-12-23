"""Check the same predictions against the earlier explicit scope alternatives."""

from argparse import ArgumentParser
from pathlib import Path

from compare_contract import paired_differences, states_by_arm
from contract_run import HERE, SOURCES, lib, load, save

STATES = {"satisfied", "violated", "not_applicable", "unknown"}
KEYS = ("task", "query", "endpoint")


def key(row):
    return tuple(row[name] for name in KEYS)


def freeze():
    sources = SOURCES["primary"]
    reference_lock = sources / "reference.lock.json"
    lib.shared.verify(reference_lock)
    references = sorted((sources / "reference").glob("part?.json"))
    cases = []
    for path in references:
        for row in load(path)["rows"]:
            alternative = row.get("alternate")
            if isinstance(alternative, dict) and alternative.get("state") in STATES:
                cases.append({name: row[name] for name in KEYS} |
                             {"primary": row["state"], "alternate": alternative["state"]})
    assert len(cases) == len({key(r) for r in cases})
    path = HERE / "interpretation_plan.json"
    save(path, {"scope": "Every earlier explicit structured alternate, applied to all arms and cohorts with matching keys.",
                "rows": cases})
    lib.old.register0(HERE / "interpretation_plan.lock.json", [Path(__file__), path, reference_lock, *references])


def apply():
    locks = [HERE / f"{s}.lock.json" for s in ("interpretation_plan", "comparison")]
    for lock in locks:
        lib.shared.verify(lock)
    alternatives = {key(r): r for r in load(HERE / "interpretation_plan.json")["rows"]}
    output = {}
    cohorts = load(HERE / "comparison.json")["cohorts"]
    for name, source in cohorts.items():
        rows, changed = [], set()
        for row in source["rows"]:
            ref = alternatives.get(key(row))
            if ref is not None:
                assert ref["primary"] == row["reference"]
                changed.add(key(row))
                row = {**row, "reference": ref["alternate"]}
            rows.append(row)
        output[name] = {"reference_substitutions": sorted(changed), "before": states_by_arm(rows, "archived_state"),
                        "after": states_by_arm(rows, "state"),
                        "new_whole_method": paired_differences(rows, "evidence_boundary", "coverage")}
    path = HERE / "interpretation.json"
    save(path, output)
    lib.old.register0(HERE / "interpretation.lock.json", [path, *locks])
    print("scope substitutions", {name: len(info["reference_substitutions"]) for name, info in output.items()})


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "apply"))
    {"freeze": freeze, "apply": apply}[parser.parse_args().phase]()
