"""Check the v31 replay evidence and the two levels of compare-join citations offline."""

from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
V30 = HERE.parent / "scale_v30_dev"
sys.path.insert(0, str(V30))

from trial import ARMS, lib, put, read, verify_intake_lock


def verify():
    subdirectories = ("codec_score", "lookup_model", "table_score")
    for name in subdirectories:
        for stage in ("scoring", "predictions", "comparison"):
            lib.shared.verify(HERE / name / f"{stage}.lock.json")
    for name in ("lookup_reference", "readable_view"):
        source = HERE / name
        verify_intake_lock(source / "delivery.lock.json", "files", source)

    codec = read(HERE / "codec_score" / "comparison.json")
    table = read(HERE / "table_score" / "comparison.json")
    sizing = read(HERE / "readable_view" / "cohort_results.json")
    table_by_position = {(r["task"], r["arm"]): r for r in read(HERE / "table_score" / "index.json")}
    assert len(table_by_position) == len(sizing["positions"]) == 32
    for s in sizing["positions"]:
        r = table_by_position[s["task"], s["arm"]]
        assert r["after_bytes"] == s["v31_readable"] and (r["after_bytes"] <= s["cap"]) == (r["status"] == "eligible")
    assert {r["arm"] for r in table["rows"]} == set(ARMS) and len(table["rows"]) == 128
    assert len(codec["rows"]) == 256

    lookup = read(HERE / "lookup_model" / "comparison.json")["rows"]
    reference = {(r["task"], r["id"]): r for r in read(HERE / "lookup_reference" / "reference.json")["rows"]}
    audit = []
    for r in lookup:
        if r["id"] not in {"K2", "K3", "D1"}:
            continue
        expected = reference[r["task"], r["id"]]
        receipts = {e for e, data in expected["fields"].items() if data.startswith("result.")}
        assert len(receipts) == 2 and receipts <= set(expected["witness_events"])
        seen = set(r["evidence"])
        audit.append({"task": r["task"], "id": r["id"], "variant": r["kind"], "exact": r["exact"],
                      "missing": r["missing"], "registered_receipts": sorted(receipts), "both_receipts": receipts <= seen,
                      "whole_registered_chain": set(expected["witness_events"]) <= seen})
    cited = {}
    for variant in ("encoded", "projected", "native"):
        attempted = [r for r in audit if r["variant"] == variant and not r["missing"]]
        cited[variant] = {"exact_and_both_receipts": [sum(r["exact"] and r["both_receipts"] for r in attempted), len(attempted)],
                          "exact_and_whole_chain": [sum(r["exact"] and r["whole_registered_chain"] for r in attempted), len(attempted)]}
    output = HERE / "citation_audit.json"
    put(output, {"counts": cited, "rows": audit})
    print("Verified request sizes, digest locks and citation levels.", cited)


if __name__ == "__main__":
    verify()
