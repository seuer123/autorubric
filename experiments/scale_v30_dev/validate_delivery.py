"""Verify the sealed comparison and normalize the reference reader's explicit alternate."""

from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from trial import ARMS, HERE, INTAKE, activate, analyses, lib, read, put, verify_intake_lock


def validate():
    activate()
    for stage in ("plan", "design", "generation", "scoring", "predictions", "comparison"):
        lib.verify(stage)
    intake_lock = INTAKE / "support.lock.json"
    verify_intake_lock(intake_lock, "files", INTAKE)
    roster, references = read(INTAKE / "roster.json"), []
    for index, suffix in enumerate(("a", "b"), 1):
        path = HERE / f"oro_reference_{suffix}"
        verify_intake_lock(path / "analysis.lock.json", "files", path)
        shard = read(path / "reference.json")["rows"]
        assert {r["task"] for r in shard} == set(roster["reference_shards"][f"part{index}"])
        assert len(shard) == 4 * len({r["task"] for r in shard})
        references.extend(shard)
    comparison = read(HERE / "comparison.json")
    assert not comparison["missing_references"]
    rows = comparison["rows"]
    assert len(rows) == len(references) * len(ARMS)
    extracted = {}
    for r in references:
        if isinstance(r.get("alternate"), str):
            # A separately frozen reader used prose with an explicit alternate state.
            statement = r["alternate"]
            assert statement.endswith("; use unknown on that reading.")
            extracted[r["task"], r["query"], r["endpoint"]] = "unknown"
    assert len(extracted) == 1
    alternate_rows = [{**r, "reference": extracted.get((r["task"], r["query"], r["endpoint"]), r["reference"])}
                      for r in rows]
    by_task = defaultdict(list)
    for row in rows:
        by_task[row["task"]].append(row)
    fully_scored = [task for task, cells in sorted(by_task.items()) if not any(r["missing"] for r in cells)]
    complete_rows = [r for r in rows if r["task"] in fully_scored]
    scores = read(HERE / "score_index.json")
    query_index = read(HERE / "query_index.json")
    for slot in scores:
        p = HERE / "score_inputs" / f"{slot['score_id']}.json"
        if not p.exists():
            continue
        packet = read(p)
        common = {k: v for k, v in packet.items() if k != "rubric"}
        assert lib.key(packet) == slot["score_id"]
        assert lib.key(common) == query_index[slot["task"]]["digest"]
    cost = comparison["costs"]
    source = cost["source_and_selection"]
    shared = {"archive_bytes": source["totals"]["source_bytes"],
              "local_read_and_projection_cpu_ns": sum(r["preprocess_cpu_ns"] for r in source["by_task"].values()),
              "joint_selectors_cpu_ns_charged_as_upper_bound": sum(r["selector_joint_cpu_ns"] for r in source["by_task"].values()),
              "additional_trajectory_download_bytes": source["totals"]["network_bytes"]}
    charges = {a: {"shared_source_and_selection": shared,
                   "generation": cost["generation"]["logical_by_arm"][a],
                   "scoring": cost["scoring"]["logical_by_arm"][a],
                   "additional_cpu_ns": cost["compile_cpu_ns"] + cost["gate_cpu_ns"] if a == "scoped" else 0}
               for a in ARMS}
    output = HERE / "delivery_audit.json"
    put(output, {"explicit_alternate_source": "Scope-sensitive reference already sealed before scoring; its explicit alternate was written as prose. Primary labels are unchanged.",
                 "alternate_cells": [list(k) + [v] for k, v in sorted(extracted.items())],
                 "alternate": analyses(alternate_rows), "fully_scored_tasks": fully_scored,
                 "fully_scored_sensitivity": analyses(complete_rows),
                 "charged_by_arm": charges,
                 "accounting_scope": "Common acquisition is charged separately to each logical arm. Selectors were timed jointly, so their shared charge is a per-arm upper bound rather than an individual CPU measurement. Query input bytes are included in scoring charges; the intake reports a separately timed Query replay.",
                 "intake_source_hash": sha256((INTAKE / "delivery.lock.json").read_bytes()).hexdigest()})
    lib.lock("delivery_audit", [Path(__file__), output, HERE / "comparison.lock.json", INTAKE / "delivery.lock.json",
                               HERE / "oro_reference_a" / "analysis.lock.json",
                               HERE / "oro_reference_b" / "analysis.lock.json"])
    print("validated", len(references), "sealed reference cells and", len(scores), "score positions",
          "with", len(fully_scored), "fully scored tasks; checked one explicit alternate", flush=True)


if __name__ == "__main__":
    validate()
