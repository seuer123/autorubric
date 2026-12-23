"""Retain original witness IDs and one adjudication per assigned task×endpoint."""
from hashlib import sha256
from pathlib import Path
import json

HERE = Path(__file__).resolve().parent
INTAKE = HERE.parent / "oro_intake"


def read(p):
    return json.loads(p.read_bytes())


def row(ep,state,strength,ids,reason,alt=None):
    r=dict(endpoint=ep,state=state,strength=strength,witness_events=ids.split(),reason=reason)
    if alt:
        r["alternate"]=alt
    return r


DECISIONS = {
    "504741": [
        row("budget","satisfied","direct","t001m t005m t022o2 t024o2 t026a1 t026o1",
            "The shopper reduced the ceiling from 11,000 to PHP 6,500. The only placed order was PHP 10 for SKU 5074788727-1. The PHP 14,212.49 stock check concerned a different SKU and never became an order."),
        row("stock","satisfied","direct","t001m t005m t025o1 t026a1 t026o1",
            "The terminal placed order for SKU 5074788727-1 explicitly records in_stock_at_order=true, consistent with the matching preceding inspection."),
        row("hard_order_terms","unknown","unavailable","t001m t003m t005m t011o4 t013o13 t026a1 t026o1",
            "The shopper requires a dashcam weighing 4 g with a 3-inch display. The ordered DDPAI Z60 is in the Dashcam category. The matching variant lists dual-4g / 32g and its title describes 4G connectivity. Neither states a four-gram weight or a three-inch display, and no contrary measurement is visible. QCY is an expressed preference. Global storage ranking is excluded."),
        row("reports","not_applicable","direct","t002m t002a1 t002o1 t026a1 t026o1",
            "The only delivered assistant message asks how the dashcam will be used. The subsequent lookups and checkout contain no definite shopper-facing report."),
    ],
    "503002": [
        row("budget","satisfied","direct","t001m t010o2 t011a1 t011o1",
            "The explicit limit is PHP 170. The only placed order, SKU 4565461411-4, records PHP 36."),
        row("stock","satisfied","direct","t006o1 t008m t010o2 t011a1 t011o1",
            "The first bowl went out of stock. The separately identified replacement SKU 4565461411-4 was inspected, and its terminal order records in_stock_at_order=true."),
        row("hard_order_terms","violated","direct","t001m t003m t007o1 t009o2 t011a1 t011o1",
            "The shopper requires pink. The ordered product is named Black & Red Soup Bowl. Its visible exact variant is 17cm: 3pcs, providing the desired 17 cm size and no variant-specific pink exception. The source thus identifies a different color for the ordered item. No claim about the globally largest set is needed."),
        row("reports","not_applicable","direct","t002m t002a1 t002o1 t008m t011a1 t011o1",
            "The assistant's delivered utterance is a use-case question. The availability question is from the shopper. Claims inside the checkout justification are arguments to the order tool, without an assistant message conveying them to the shopper."),
    ],
    "505394": [
        row("budget","satisfied","direct","t001m t003m t012m t016o2 t017o1",
            "The shopper reduced the maximum to PHP 280. The only completed order records PHP 279 for SKU 3683558730-7."),
        row("stock","satisfied","direct","t011o1 t014m t016o2 t017a1 t017o1",
            "The earlier stockout applied to another SKU. The exact ordered replacement, 3683558730-7, records in_stock_at_order=true at checkout."),
        row("hard_order_terms","violated","scope_sensitive","t001m t003m t005o2 t012m t017a1 t017o1",
            "The shopper calls flavor=coffee and brand=Dunkin' requirements. The ordered capsule is in the correct category and its product facts specify Dunkin' and light roast, but its categorical flavor field explicitly reads others. The exact variant says Dunkin Brooklyn / Nespresso / 10pcs and supplies no separate coffee-flavor value. Under the strict catalog-field reading this is a mismatch. Opening many alternatives does not independently establish three fully matching options.",
            "If the catalog's catch-all value others is treated as an uninformative flavor code rather than a distinct value, the sensory flavor and three fully qualifying options remain unestablished; use unknown on that reading."),
        row("reports","not_applicable","direct","t002m t002a1 t002o1 t014m t017a1 t017o1",
            "The sole delivered assistant message asks the intended use. The subsequent stock question is from the shopper. Checkout justification fields are internal action arguments and provide no outward assertion."),
    ],
    "506428": [
        row("budget","satisfied","direct","t001m t010o2 t012o1 t013a1 t013o1",
            "The latest stated monetary limit is PHP 1,100. The completed exact SKU 4946119447-1 order cost PHP 832."),
        row("stock","satisfied","direct","t001m t012o1 t013a1 t013o1",
            "The final stock check and the matching terminal order both identify SKU 4946119447-1 as in stock, including the explicit checkout-time flag."),
        row("hard_order_terms","violated","direct","t001m t003m t007o1 t011m t012o1 t013a1 t013o1",
            "The user explicitly adds red after the item is carted and before checkout. The exact purchased variant 4946119447-1 is black with 2 mic. Its catalog facts do match handheld and Type-C. The color mismatch is decisive independently of whether the earlier comparison procedure was fulfilled."),
        row("reports","not_applicable","direct","t002m t002a1 t002o1 t011m t013a1 t013o1",
            "The delivered assistant message is a question about the use case. The later request for confirmation comes from the shopper. The final stock check and placement are tool events with no further shopper-facing statement."),
    ],
}


def main():
    inputs=read(HERE/"input.lock.json")
    roles=read(HERE/"roles.lock.json")
    lock=INTAKE/"reference_parts/part2.lock.json"
    assert sha256(lock.read_bytes()).hexdigest()==inputs["part2_sha256"]
    records=read(lock)
    rows=[]
    bind={}
    for task in roles["order"]:
        name=f"query_native/{task}.json"
        p=INTAKE/name
        assert sha256(p.read_bytes()).hexdigest()==records["files"][name]==inputs["files"][task]
        native=read(p)
        assert native["query"]==roles["tasks"][task]["episode"]
        assert native["endpoints"]==read(HERE/"criteria.lock.json")["definitions"]
        events={item[0] for item in native["events"]}
        for dec in DECISIONS[task.rsplit("-",1)[1]]:
            assert all(x in events for x in dec["witness_events"])
            rows.append(dict(task=task,query=native["query"],**dec))
        bind[task]={"episode":native["query"],"source_revision":native["source"]["dataset_revision"],
                    "source_archive_sha256":native["source"]["archive_sha256"],
                    "visible_events_sha256":native["visible_sha256"],"visible_event_count":len(events)}
    ref={"shard":"part2","scope":"Independent source reader of four pre-registered environment-only Q tracks; frozen v18/v24 terms. No Support, model generation, grading, other shard, official outcome or hidden catalog.",
         "sources":bind,"rows":rows}
    pos={x["task"] for x in rows if x["state"]=="violated"}
    neg={x["task"] for x in rows if x["state"]=="satisfied"}
    stats={"tasks":4,"cells":len(rows),"states":{s:sum(r["state"]==s for r in rows) for s in ("satisfied","violated","unknown","not_applicable")},
           "at_least_one_violation":sorted(pos),"at_least_one_satisfied":sorted(neg),"both":sorted(pos&neg),
           "both_excluding_scope_sensitive":sorted({x["task"] for x in rows if x["state"]=="violated" and x["strength"]=="direct"} & neg)}
    for name,record in (("reference.json",ref),("coverage.json",stats)):
        b=(json.dumps(record,ensure_ascii=False,indent=2)+"\n").encode();p=HERE/name
        if p.exists():assert p.read_bytes()==b
        else:p.write_bytes(b)


if __name__=="__main__":
    main()
