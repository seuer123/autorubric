"""Inspect whether retained literal witnesses still align after object/time guards."""

from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from requirements_probe import HOME, fields, read, seal, selection, source
from verify_probe import auditable_readback, link_structure


def admissible(witness, index):
    kind = witness["kind"]
    if kind == "authority":
        return None
    cites = [(c, index[c["address"]]) for c in witness["citations"]]
    receipts = [(c, row) for c, row in cites if row["role"] == "toolResult"]
    target = witness["target"]
    for cite, receipt in receipts:
        if len(receipt["text"]) <= 1:
            continue
        if not any(target in fragment and cite["quote"] in fragment for fragment in receipt["text"]):
            return "clipped_receipt_target_separate_from_claim"
    if kind == "readback" and not auditable_readback(witness, index):
        return "no_ordered_write_read_with_same_distinctive_target"
    if kind in ("ack", "prerequisite") and not link_structure(witness, index):
        return "missing_linked_action_and_receipt"
    return None


def count(path):
    old = read(path)
    output = {}
    for task, r in old["track_outputs"].items():
        views, baseline = source(task)
        filters = {}
        rejected = Counter()
        evidence_count = 0
        for slot, value in r.items():
            if value is None:
                filters[slot] = None
                continue
            index = fields({slot: views[slot]}, False)
            keep = []
            for witness in value["witnesses"]:
                reason = admissible(witness, index)
                if reason:
                    rejected[reason] += 1
                else:
                    keep.append(witness)
            evidence_count += len(keep)
            filters[slot] = {"witnesses": keep}
        if len(filters) == 4 and all(filters.values()):
            output[task] = {"after_object_time_guards": selection(baseline, filters),
                            "retained_witnesses": evidence_count, "removed_witnesses_by_reason": dict(rejected)}
    return output


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=HOME / "results.json")
    p.add_argument("--output", type=Path, default=HOME / "binding_sensitivity.json")
    args = p.parse_args()
    details = count(args.input)
    result = {"scope": "Sensitivity on already exposed Support only. Filtering cannot prove policy semantics or legitimate execution.", "tasks": details}
    seal(args.output, result)
    for task, r in details.items():
        d = r["after_object_time_guards"]
        print(task, r["retained_witnesses"], r["removed_witnesses_by_reason"],
              d["historical_tool_coverage"], d["requirement_coverage"], d["candidate"])
