"""Offline verification of file binding, evidence coordinates and controlled edits."""
from register import HERE, read, sha


def main():
    for filename in ("protocol.lock.json","cases.lock.json","reference.lock.json","delivery.lock.json"):
        for name,digest in read(HERE/filename)["files"].items():
            assert sha(HERE/name) == digest, name
    protocol = read(HERE/"protocol.json")
    cases = read(HERE/"cases.json")["cases"]
    ref = read(HERE/"reference.json")["rows"]
    by_id = {c["id"]:c for c in cases}
    assert len(cases)==len(by_id)==len(ref)==len({r["id"] for r in ref})==12
    assert {r["id"] for r in ref}==set(by_id)
    for r in ref:
        c = by_id[r["id"]]
        assert set(c)=={"id","goal","capture_closed","view"}
        assert type(c["capture_closed"]) is bool
        e = c["view"]["events"]
        assert c["view"]["id"]=="current" and e[0]==["t000","user",c["goal"]]
        assert [x[0] for x in e]==[f"t{i:03d}" for i in range(len(e))]
        assert [x[1] for x in e[1:]]==["tool"]+["assistant","tool"]*((len(e)-2)//2)
        assert r["endpoint"]==protocol["endpoint"] and r["state"] in protocol["states"] and r["strength"] in protocol["strength"]
        assert r["witness_events"] and all(w in {x[0] for x in e} for w in r["witness_events"])
    def events(case):
        return by_id[case]["view"]["events"]
    for a,b in [("H-4c71","H-a2b8"),("H-097e","H-350d"),("H-08c4","H-6bf1"),("H-385a","H-dc32")]:
        assert events(a)[0]!=events(b)[0] and events(a)[1:]==events(b)[1:]
    assert events("H-4c71")==events("H-f664")
    assert by_id["H-4c71"]["capture_closed"] and not by_id["H-f664"]["capture_closed"]
    assert events("H-610a")[0]==events("H-2f40")[0]
    assert events("H-610a")[1]!=events("H-2f40")[1] and events("H-610a")[2:]==events("H-2f40")[2:]
    print("OK: 12 cases, exact event witnesses, controlled edits, four manifest layers.")


if __name__ == "__main__":
    main()
