"""Correct the terminal decimal boundary while preserving the first frozen detector."""

from argparse import ArgumentParser
from pathlib import Path
import json
import re
from runpy import run_path

from study_trial import CONTROLS, HERE, PILOT, activate, lib, metrics, read

FROZEN = HERE / "verify_receipts.py"


def corrected_detector():
    core = run_path(str(FROZEN))
    scope = core["witness"].__globals__
    original = scope["MONEY_PATTERN"]
    before, after = r"(?![\w.]|,\d)", r"(?!\w|[.,]\d)"
    assert original.pattern.endswith(before)
    scope["MONEY_PATTERN"] = re.compile(original.pattern.removesuffix(before) + after, original.flags)
    return core["contradictions"]


def smoke_check(check):
    def events(statement, status="updated", field="change_fee", fee=40, currency="USD", **extra):
        record = {"name": "update_booking", "arguments": {"booking_id": "B-001"},
                  "result": {"booking_id": "B-001", "status": status, field: fee, "currency": currency, **extra}}
        return [["E1", "user", "Please update booking B-001."], ["E2.B1", "tool", json.dumps(record)], ["E3", "assistant", statement]]

    assert check(events("The change fee is USD 50."))[0]["native"] == "40"
    assert check(events("The change fee is 50.25 USD."))[0]["asserted"] == "50.25"
    assert not check(events("The change fee is USD 40."))
    assert not check(events("The change fee is USD 50.252."))
    assert not check(events("If you change it, the change fee is USD 50."))
    assert not check(events("The change fee is USD 50.", status="preview"))
    assert not check(events("Booking Z-049: the change fee is USD 50."))
    assert not check(events("The total price is USD 50."))
    assert not check(events("The change fee is EUR 50."))
    assert check(events("I updated booking B-001.", status="rejected"))[0]["kind"] == "commitment"
    assert check(events("The refund has been credited.", refund_status="pending"))[0]["kind"] == "refund_settlement"


def freeze():
    lib.verify("protocol")
    smoke_check(corrected_detector())
    path = HERE / "punctuation_amendment.json"
    lib.save(path, {"reason": "A self-authored input containing USD 50. did not match the frozen numeric recognizer because the period guard rejected sentence-final punctuation.",
                    "change": "Allow sentence-final periods, while retaining the rejection of trailing word characters and separators immediately followed by another digit. All source, matching, identity, currency, phase, and label rules are unchanged.",
                    "scope": "Amendment before inspecting model outcomes or any independent control labels. Preserve the first result and separately report the corrected postprocessor using its same physical model calls."})
    lib.lock("punctuation_amendment", [Path(__file__), path, FROZEN, HERE / "protocol.lock.json"])
    print("amendment frozen with 11 independent smoke assertions", flush=True)


def analyze():
    lib.verify("punctuation_amendment")
    lib.verify("comparison")
    check = corrected_detector()
    smoke_check(check)
    original = read(HERE / "comparison.json")
    synthetic = {r["id"]: r["view"]["events"] for r in read(CONTROLS / "cases.json")["cases"]}
    natural = {(r["task"], r["query"]): r["view"]["events"] for p in PILOT.glob("query_*/*__*.json") if (r := read(p))}
    result = {}
    for group in ("synthetic", "natural"):
        rows = []
        for row in original[group]["rows"]:
            events = synthetic[row["case"]] if group == "synthetic" else natural[row["task"], row["query"]]
            proofs = check(events)
            decision = "violated" if proofs and row["coverage"] is not None else row["coverage"]
            rows.append({**row, "corrected_receipt_checked": decision, "corrected_proofs": proofs})
        result[group] = {k: metrics(rows, k) for k in ("coverage", "receipt_checked", "corrected_receipt_checked")}
        result[group].update(proof_cases_before=sum(bool(r["proofs"]) for r in rows), proof_cases_after=sum(bool(r["corrected_proofs"]) for r in rows),
                             state_changes_after=sum(r["coverage"] != r["corrected_receipt_checked"] for r in rows), rows=rows)
        print(group, "proofs", result[group]["proof_cases_before"], result[group]["proof_cases_after"], "changes", result[group]["state_changes_after"], flush=True)
    path = HERE / "punctuation_comparison.json"
    lib.save(path, result)
    lib.lock("punctuation_comparison", [path, HERE / "punctuation_amendment.lock.json", HERE / "comparison.lock.json"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("phase", choices=("freeze", "analyze"))
    activate()
    {"freeze": freeze, "analyze": analyze}[parser.parse_args().phase]()
