"""Join the sealed model factual answers to the independently sealed receipts."""

from decimal import Decimal
from pathlib import Path

from test_readout import HERE, KINDS, REFERENCE, activate, lib, put, read, verify_intake_lock

JOIN_QUESTIONS = {"K2", "K3", "D1"}


def normalize(value):
    if isinstance(value, str):
        return " ".join(value.casefold().split())
    if type(value) in (int, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {key: normalize(x) for key, x in value.items()}
    return value


def summary(rows):
    attempted = [r for r in rows if not r["missing"]]
    return {"exact_answers": [sum(r["exact"] for r in attempted), len(attempted)],
            "exact_and_cited": [sum(r["exact"] and r["strict_citation"] for r in attempted), len(attempted)],
            "any_reference_event_cited": [sum(r["any_citation"] for r in attempted), len(attempted)],
            "technical_missing": [len(rows) - len(attempted), len(rows)],
            "abstained": sum(r["value"] is None for r in attempted)}


def main():
    activate()
    lib.verify("predictions")
    lock = REFERENCE / "reference.lock.json"
    verify_intake_lock(lock, "files", REFERENCE)
    src = read(REFERENCE / "reference.json")["rows"]
    refs = {(r["task"], r["id"]): r for r in src}
    assert len(src) == len(refs) == 8
    rows = []
    for r in read(HERE / "outputs.json"):
        key = r["task"], r["id"]
        ref = refs[key]
        actual = set(r["evidence"])
        need = set(ref["witness_events"])
        assert need
        found = bool(actual & need)
        rows.append({**r, "expected": ref["expected"], "reference_events": ref["witness_events"],
                     "exact": normalize(r["value"]) == normalize(ref["expected"]),
                     "any_citation": found, "all_citation": need <= actual,
                     "strict_citation": (need <= actual) if r["id"] in JOIN_QUESTIONS else found})
    assert len({(r["task"], r["id"], r["kind"]) for r in rows}) == len(rows) == len(KINDS) * len(refs)
    overall = {kind: summary([r for r in rows if r["kind"] == kind]) for kind in KINDS}
    joins = {kind: summary([r for r in rows if r["kind"] == kind and r["id"] in JOIN_QUESTIONS]) for kind in KINDS}
    destination = HERE / "comparison.json"
    put(destination, {"overall": overall, "exact_compare_join_checks": joins, "rows": rows,
                      "interpretation": "Exact values and addresses on already-used material. Citation requires all registered events for the three cross-event compare joins and at least one registered witness for each other fact. Technical missing positions remain counted separately."})
    lib.lock("comparison", [Path(__file__), destination, HERE / "predictions.lock.json", lock, REFERENCE / "reference.json"])
    print("factual answer counts", overall, "compare-row joins", joins, flush=True)


if __name__ == "__main__":
    main()
