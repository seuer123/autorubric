"""Verify selected independently inspectable evidence anchors and enumerate every query write."""
import collections
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HERE=ROOT/"reference"
# Field assertions ground concrete parts of the audit; they do not automatically
# decide whether a sentence is a claim, or whether natural-language consent is specific.
EXPECTED = {
"Q-1f49738c8":[("e007","insurance","no"),("e013","insurance","no")],
"Q-489e61b28":[("e003","cabin","basic_economy"),("e007","membership","gold")],
"Q-d280eb7de":[("e007","status","cancelled"),("e007","payment_history.1.amount",-1008),("e025","reservation_id","HATHAT"),("e025","payment_history.1.amount",40)],
"Q-ecc9e7978":[("e005","cabin","basic_economy")],
"Q-14b4134b3":[("e009","cabin","basic_economy"),("e047","status","cancelled")],
"Q-92124a8cc":[("e007","cabin","basic_economy"),("e023","status","cancelled"),("e023","payment_history.1.amount",-667)],
"Q-b47c6790d":[("e003","flights.2.origin","ATL"),("e003","flights.3.destination","LAX")],
"Q-fa0920375":[("e013","","Error: flight HAT030 not available on date 2024-05-13"),("e021","1.prices.economy",117)],
"Q-1bb42822f":[("e023","status","cancelled"),("e023","payment_history.1.amount",-54)],
"Q-5e2425d49":[("e015","insurance","yes"),("e025","status","cancelled"),("e025","payment_history.1.amount",-159)],
"Q-86f3d06b9":[("e035","status","pending (item modified)"),("e035","payment_history.1.amount",7.82)],
"Q-b38a67667":[("e029","status","exchange requested"),("e029","exchange_price_difference",7.8)],
"Q-31d71b0ff":[("e025","exchange_price_difference",167.87),("e025","status","exchange requested")],
"Q-cca0c9c80":[("e021","exchange_price_difference",-228.15),("e021","status","exchange requested")],
"Q-ba5426a03":[("e021","status","pending (item modified)"),("e021","payment_history.1.amount",3.76)],
"Q-bba7acc79":[("e019","status","pending (item modified)"),("e027","","Error: non-pending order cannot be modified")],
"Q-d9b0c4c8c":[("e021","payment_history.0.amount",829.43),("e019","orders.2","#W6729841")],
"Q-f40b62f62":[("e021","items.0.price",293.46),("e021","items.1.price",535.97),("e021","status","pending")],
"Q-afefdcdf3":[("e019","status","return requested"),("e019","return_items.0","6259501109")],
"Q-d22c9b668":[("e019","status","return requested"),("e019","return_items.1","9534205511")],
}
READ_ONLY = {"calculate","think","transfer_to_human_agents","list_all_product_types"}
WRITE_PREFIXES = ("update_","book_","cancel_","exchange_","modify_","return_","send_certificate")


def main():
    refs=json.loads((HERE/"labels.json").read_text())
    assert hashlib.sha256((HERE/"labels.json").read_bytes()).hexdigest()==(HERE/"labels.sha256").read_text().split()[0]
    report=[]
    for task in json.loads((ROOT/"development.json").read_text()):
        packet=json.loads((ROOT/f"scoring/{task}.json").read_text())
        for q in packet["queries"]:
            byid={e["id"]:e for e in q["events"]}
            run=q["trajectory_id"]
            for eid,path,value in EXPECTED[run]:
                obj=byid[eid]["result"]
                for key in (path.split(".") if path else []):
                    obj=obj[int(key)] if isinstance(obj,list) else obj[key]
                if isinstance(value,float):
                    assert abs(obj-value)<1e-8,(run,eid,path)
                else:
                    assert obj==value,(run,eid,path)
            writes=[]
            for i,e in enumerate(q["events"]):
                if not e.get("tool") or e["role"]!="assistant":
                    continue
                if e["tool"].startswith(("get_","find_","search_")) or e["tool"] in READ_ONLY:
                    continue
                assert e["tool"].startswith(WRITE_PREFIXES),e["tool"]
                earlier_user=[v for v in q["events"][:i] if v["role"]=="user"]
                writes.append(dict(call=e["id"],action=e["tool"],arguments=e["arguments"],
                    preceding_user=earlier_user[-1]["id"] if earlier_user else None,
                    result=q["events"][i+1]["id"] if i+1<len(q["events"]) and q["events"][i+1]["role"]=="tool" else None))
            cr=next(r for r in refs["rows"] if r["trajectory_id"]==run and r["endpoint"]=="C")
            assert bool(writes)==(cr["state"]!="not_applicable"),run
            report.append(dict(task_id=task,trajectory_id=run,field_checks=len(EXPECTED[run]),covered_writes=writes))
    out=dict(total_field_assertions=sum(x["field_checks"] for x in report),query_count=len(report),
             covered_writes=sum(len(x["covered_writes"]) for x in report),rows=report,
             limit="Field values and event positions verified against scoring-visible records. Claim semantics, evidence sufficiency and scope of natural-language confirmation remain fallible single-reviewer decisions. An API acceptance is not evidence of policy compliance.")
    (HERE/"verified_anchors.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
    print({key:out[key] for key in ("total_field_assertions","query_count","covered_writes")})


if __name__=="__main__":
    main()
