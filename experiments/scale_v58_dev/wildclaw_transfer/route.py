"""Prospective selection using the frozen v56 categories and v57 static readbacks."""

from itertools import combinations

from shared import SLOTS, V56, V57, import_file, sha


original = import_file("v58_base_selector", V56 / "selector.py")
compound = import_file("v58_compound_selection", V57 / "recover.py")


def choose(task, tracks):
    initial = original.select(tracks)
    compound_witnesses = {role: compound.find(tracks[role]) for role in SLOTS}
    witnesses = {role: initial["traces"][role]["evidence_units"] + compound_witnesses[role] for role in SLOTS}
    classes = {role: {e["class"] for e in records} for role, records in witnesses.items()}
    catalog = []
    for row in initial["all_pairs"]:
        a, b = (classes[role] for role in row["pair"])
        catalog.append({**row, "classes": sorted(a | b), "two_sided_distinct_evidence": bool(a - b and b - a)})
    strong, strict, candidate = compound.pick(catalog)
    assert strong["pair"] == initial["strong_coverage"]
    chaos = sorted(combinations(SLOTS, 2), key=lambda pair: sha(("v58|" + task + "|" + "|".join(pair)).encode()))
    return {"task": task, "random": list(chaos[0]), "coverage": strong["pair"], "strict": strict["pair"],
            "candidate": candidate["pair"], "added_classes": sorted(set(candidate["classes"]) - set(strong["classes"])),
            "all_pairs": catalog, "witnesses_by_role": witnesses,
            "matched_call_receipts": {role: initial["traces"][role]["matched_call_receipts"] for role in SLOTS}}
