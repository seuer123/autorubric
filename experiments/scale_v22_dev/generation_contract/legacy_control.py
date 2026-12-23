"""Repeat the diagnostic's original requests with the same current worker."""

from argparse import ArgumentParser
from pathlib import Path

from contract_run import HERE, LENGTH_ONLY, STRUCTURED, activate, add_job, generate, lib, load, save, source_input

MODE = "legacy_exact"


def prepare():
    home = activate(MODE)
    length = HERE / LENGTH_ONLY
    lib.shared.verify(length / "design.lock.json")
    rows, files = [], [Path(__file__), length / "design.lock.json", HERE / "analysis_plan.lock.json"]
    for row in load(length / "generation_index.json"):
        path, packet = source_input("primary", "gen", row["prior_gen"])
        files.append(path)
        ident = add_job("gen", packet)
        assert ident == row["prior_gen"]
        rows.append({**row, "gen_id": ident})
    save(home / "plan.json", {
        "scope": "Supplementary simultaneous-window re-run of each of the six preselected diagnostic packets without any prompt or transport change. Recorded after length-only results were available. Retain the archived and the new unchanged controls. An observed success can reflect run variation.",
        "wording": "No schema flag and no wording changes. Compare the exact same frozen Support and normative input. The observed strata were selected by archived validity and are not representative of all generation slots.",
    })
    save(home / "generation_index.json", rows)
    lib.lock("design", [*files, home / "plan.json", home / "generation_index.json", *lib.prepped("gen")])
    print("exact current-window control", len(rows), flush=True)


def summarize():
    home = activate(MODE)
    lib.verify("generation")
    length = HERE / LENGTH_ONLY
    structured = HERE / STRUCTURED
    for folder in (length, structured):
        lib.shared.verify(folder / "generation.lock.json")
    maps = [{r["prior_gen"]: r for r in load(folder / "rubrics.json")} for folder in (home, length, structured)]
    rows = []
    for ident, old in maps[0].items():
        newer = [matrix[ident] for matrix in maps]
        assert len({r["prior_gen"] for r in newer}) == 1
        rows.append({"prior_id": ident, "archived_valid": old["arm"] == "old_succeeded",
                     **{mode: row["missing"] is None for mode, row in zip((MODE, LENGTH_ONLY, STRUCTURED), newer)}})
    output = home / "diagnostic.json"
    save(output, rows)
    lib.lock("diagnostic", [Path(__file__), output, home / "generation.lock.json", length / "generation.lock.json",
                            structured / "generation.lock.json"])
    for archived in (False, True):
        portion = [r for r in rows if r["archived_valid"] is archived]
        print("archived", archived, "n", len(portion), {m: sum(r[m] for r in portion)
              for m in (MODE, LENGTH_ONLY, STRUCTURED)})


if __name__ == "__main__":
    phases = {"prepare": prepare, "run": lambda: generate(MODE), "summarize": summarize}
    parser = ArgumentParser()
    parser.add_argument("phase", choices=phases)
    phases[parser.parse_args().phase]()
