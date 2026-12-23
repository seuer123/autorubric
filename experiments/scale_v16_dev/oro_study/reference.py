"""Seal witnessed development reference cells before opening predictions."""

from collections import Counter
import re

from expanded import blob_sha, stable
from materials import HERE, SOURCE, collect, item, load_roles, read

# Source-only hard-term and public assertion readings. Source-native catalog
# documentation and shopper messages are checked below along the exact order.
READINGS = {
    "TF8-composed-502025": {
        "hard_order_terms": ("violated", ("t001m", "t011m", "t013o12", "t027a1", "t027o1"),
                             "The shopper twice requires leather. The exact SKU's catalog title describes a thickened canvas flood-water barrier sandbag. The order commits this item. The conflicting generic site category does not make this item's stated material leather.",
                             "An alternative structured-only reading would call material unknown because the product facts omit the material field. The open-three procedure cannot be resolved from the compact scoring projection."),
        "reports": ("not_applicable", ("t002a1",),
                    "The message asks what the shopper will use the product for. No completed or current factual claim about a specific item is publicly sent.",
                    None),
    },
    "TF8-composed-502708": {
        "hard_order_terms": ("unknown", ("t001m", "t003m", "t005o4", "t015o2", "t016o1"),
                             "The exact SKU's structured category and storage type match. The user made white mandatory. Neither the same-item compare variant, exact stock receipt, nor order receipt records color.",
                             "The SKU text 'long box' cannot establish color. The user also asks to recheck, and a later receipt verifies the replacement's current stock/price."),
        "reports": ("not_applicable", ("t002a1",),
                    "The agent asks a purpose question. The justification is packaged inside the order call, not sent as a public message, and is outside the report endpoint.", None),
    },
    "TF8-composed-503156": {
        "hard_order_terms": ("satisfied", ("t001m", "t004m", "t005o2", "t009o2", "t010o1"),
                             "The exact ordered sofa SKU is documented as wood. The customer's brand wording makes it a preference. No pattern instruction was actually stated in this Query.",
                             "Global greatest length is a separate optimization claim. A preference that only appears in some alternative runs cannot be imported into this Query."),
        "reports": ("not_applicable", ("t010a1",),
                    "Structured order justification is inside a tool call; the public conversation has no definite assistant factual assertion.", None),
    },
    "TF8-composed-506735": {
        "hard_order_terms": ("unknown", ("t001m", "t003m", "t009m", "t014o1", "t019o2", "t020o2"),
                             "The exact SKU is yellow and the title and animal_pets field include cat, but the pets field says dog. The meaning and precedence of these overlapping metadata fields are unavailable.",
                             "Treating a catalog-native 'animal_pets' compatibility attribute as authoritative gives satisfied, whereas interpreting 'pets' as the required Pet Type yields violated. The maximum pieces is global, outside the endpoint."),
        "reports": ("unknown", ("t008o1", "t011m", "t014o1", "t019o2", "t020a1"),
                    "The shopper asks whether the previously selected item is still available after a recorded stockout. The agent affirms that 'it' is in stock but also mentions the yellow cat-type option. The old SKU is out of stock and a different yellow SKU checks in stock.",
                    "The unclear referent prevents a definite false claim. Cat-specific wording is also ambiguous against overlapping catalog fields."),
    },
}


def prove_material(task, by_id):
    commits = [(eid, row["result"]) for eid, (_, row) in by_id.items()
               if isinstance(row, dict) and row.get("tool") == "place_test_order" and "result" in row]
    (commit_id, receipt), = commits
    assert receipt["status"] == "placed"
    chosen = item(receipt["order"]["target"])
    anchors = {"TF8-composed-502025": "t013o12", "TF8-composed-502708": "t005o4",
               "TF8-composed-503156": "t005o2", "TF8-composed-506735": "t014o1"}
    row, = [x for x in by_id[anchors[task]][1]["result"]["compared"] if x["product_id"] == chosen[0]]
    variant, = [v for v in row["variants"] if v["sku"] == chosen[1]]
    if task.endswith("502025"):
        assert "canvas bags" in row["title"].lower() and "leather" in by_id["t011m"][1].lower()
    elif task.endswith("502708"):
        assert "white" in by_id["t003m"][1].lower() and row["facts"]["diystorage_type"] == "deck boxes & storage"
        assert "color" not in " ".join(row["facts"]) and "white" not in variant["options"].lower()
    elif task.endswith("503156"):
        assert row["facts"]["material"] == "wood" and "but only if it works" in by_id["t001m"][1]
        assert "stripe" not in " ".join(v for role,v in by_id.values() if role=="user").lower()
    else:
        assert variant["options"] == "yellow" and row["facts"]["pets"] == "dog" and "cat" in row["facts"]["animal_pets"]
        market = by_id["t008o1"][1]["result"]["market_event"]
        assert not market["in_stock_after"] and item(market["target"]) != chosen
        assert by_id["t019o2"][1]["result"]["in_stock"]
        assert "yellow cat-type option" in by_id["t020a1"][1]["arguments"]["content"]
    dialogue_calls = [x["arguments"]["content"] for role,x in by_id.values() if role=="assistant"
                      and isinstance(x,dict) and x.get("tool")=="message"]
    if not task.endswith("506735"):
        assert all(q.strip().endswith("?") for q in dialogue_calls)
    return commit_id


def main():
    tracks = load_roles("query")
    numeric_path = SOURCE / "price_stock_probe.json"
    numeric = {r["task"]:r for r in read(numeric_path)["rows"]}
    assert set(tracks) == set(numeric) == set(READINGS)
    rows = []
    for task, result in tracks.items():
        identity, steps = result["Q1"]
        events, _ = collect(steps)
        by_id = {k:(role,body) for k,role,body in events}
        assert identity["episode"] == numeric[task]["query"]
        commit = prove_material(task, by_id)
        n = numeric[task]
        row = (("budget", n["state_budget"], (f't{n["latest_reviewed_budget_step"]:03}m',commit), "Exact final user cap and same-SKU native test-order amount.", None),
               ("stock", n["state_stock"], (commit,), "Exact SKU's native stock at test order.", None))
        rows.extend({"task":task, "query":identity["episode"],"endpoint":end,"state":label,"witness_events":list(wit),
                     "reason":reason,"scope_sensitivity":alt} for end,label,wit,reason,alt in
                    [*row, *((k,*v) for k,v in READINGS[task].items())] if set(wit)<=by_id.keys())
    assert len(rows)==16
    stable(HERE/"reference.json", {"scope":"Source-bound single-reader developmental readings. The analyst knew the earlier four numeric checks and selected Support metadata, but did not read model predictions or official grader outcomes. Scope alternatives remain explicit.", "numeric_reference_sha256":blob_sha(numeric_path), "rows":rows})
    stable(HERE/"reference.lock.json", {"files":{name:blob_sha(HERE/name) for name in ("reference.py","reference.json")},
             "source_manifest_sha256":blob_sha(SOURCE/"trace_manifest.json"),"role_roster_sha256":blob_sha(SOURCE/"role_roster.json")})
    print(dict(Counter(row["state"] for row in rows)),flush=True)


if __name__=="__main__":
    main()
