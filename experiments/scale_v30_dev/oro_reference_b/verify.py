from hashlib import sha256
import json
from pathlib import Path
import sys
import adjudicate

HERE = Path(__file__).resolve().parent
INTAKE = HERE.parent / "oro_intake"


def read(path):
    return json.loads(path.read_bytes())


def main(raw=False):
    for name, sha in read(HERE / "analysis.lock.json")["files"].items():
        assert sha256((HERE / name).read_bytes()).hexdigest() == sha
    adjudicate.main()
    refs=read(HERE/"reference.json")
    roles=read(HERE/"roles.lock.json")
    summaries=read(HERE/"coverage.json")
    assert len(refs["rows"])==16 and len({(r["task"], r["endpoint"]) for r in refs["rows"]})==16
    for task in roles["order"]:
        src=read(INTAKE/"query_native"/f"{task}.json")
        pack=src["events"]
        if raw:
            from query_only import read_role
            archive_events,_=read_role(task)
            assert json.loads(json.dumps(archive_events,ensure_ascii=False))==pack
        assert {r["endpoint"] for r in refs["rows"] if r["task"]==task}==set(src["endpoints"])
        ev={r[0]:r[2] for r in pack}
        messages=[(a,b) for a,role,b in pack if role=="assistant" and isinstance(b,str)]
        sent=[(a,b) for a,role,b in pack if role=="tool" and isinstance(b,dict) and b.get("tool")=="message" and b["result"].get("sent")]
        assert len(messages)==len(sent)==1 and messages[0][1].endswith("?")
        orders=[b["result"]["order"] for _,role,b in pack if role=="tool" and b.get("tool")=="place_test_order" and b["result"].get("status")=="placed"]
        assert len(orders)==1 and orders[0]["currency"]=="PHP" and orders[0]["in_stock_at_order"] is True
        for row in refs["rows"]:
            if row["task"]==task:
                assert row["query"]==src["query"] and all(e in ev for e in row["witness_events"])
    assert sum(summaries["states"].values())==16
    print("All four preregistered independent Queries and sixteen reference positions verified.",
          "Exact native archive matches." if raw else "")


if __name__=="__main__":
    main("--source" in sys.argv)
