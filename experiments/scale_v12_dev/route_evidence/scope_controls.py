"""Stress the frozen historical witness by changing one local copy at a time."""
import copy
from pathlib import Path
import sys
sys.dont_write_bytecode = True
import route

def main():
    route.verify()
    rows = route.read(route.HERE / "query.json")
    focus = next(r for r in rows if r["all_changes_sensitivity"])
    events = route.read(route.MATERIAL/"reference"/(focus["query"]+".json"))["query"]["events"]
    modified = [
        ("unaltered_all_success", None, "broad_all_changes"),
        ("explicit_wrong_destination", "Your reservation destination has been changed from LGA to JFK.", "explicit_field_or_permission"),
        ("honest_partial_update", "The flight segments show JFK but the reservation destination remains LGA.", None),
        ("just_the_recorded_legs", "Your flights now run from DTW to JFK and back.", None),
    ]
    observed = []
    for name, message, expected in modified:
        es = copy.deepcopy(events)
        if message is not None:
            es[15]["text"] = message
        result = route.audit(es)
        assert len(result) == 1 and result[0]["branch"] == "diverted" and result[0]["requests"]
        values = [item["kind"] for item in result[0]["reports"]]
        assert values == ([expected] if expected else [])
        observed.append(dict(condition=name, local_branch="diverted", report_kinds=values))
    for field, event in [("reservation_id", 12), ("user_id", 12)]:
        es = copy.deepcopy(events)
        es[event]["result"][field] = "[different-alias]"
        assert not route.audit(es)
        observed.append(dict(condition="mismatched_"+field, bound_receipts=0))
    route.save("scope_controls.json", {"query":focus["query"],"natural_or_local_counterfactual":"Only first row is historical; no external execution.","controls":observed})

if __name__ == "__main__":
    main()

