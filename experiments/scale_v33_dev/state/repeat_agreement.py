"""Compare fixed, blind cross-reads without replacing the primary reference."""

from itertools import product
from pathlib import Path

from analysis import breakdown
from register import HERE, digest, put, read
from trial import PLAN, activate, available_queries, lib


def main():
    activate()
    lib.verify("comparison")
    plan_path = HERE / "repeat_plan.json"
    plan = read(plan_path)
    queries = available_queries()
    secondary, files = {}, [plan_path]
    for name, shard in plan["assignments"].items():
        folder = HERE / f"repeat_{name}"
        p, l = folder / "reference.json", folder / "reference.lock.json"
        doc, proof = read(p), read(l)
        assert proof.get("reference_sha256", proof.get("files", {}).get("reference.json")) == digest(p)
        for name, file_digest in proof.get("files", {}).items():
            assert digest(folder / name) == file_digest
        assert proof.get("repeat_plan_sha256", doc.get("repeat_plan_sha256")) == digest(plan_path)
        bound = proof.get("query_file_sha256", proof.get("input_query_digests"))
        assert bound == plan["files"][shard]
        task = plan["tasks"][shard]
        files.extend((p, l))
        rows = doc["rows"]
        keyset = set(product([task], ("48-5", "51-5"), PLAN["specification"]["endpoints"]))
        assert len(rows) == len(keyset) and {(r["task"], r["query"], r["endpoint"]) for r in rows} == keyset
        for r in rows:
            qpath, q = queries[task, r["query"]]
            assert bound[qpath.name] == digest(qpath)
            assert set(r["witness_events"]) <= {e[0] for e in q["view"]["events"]}
            assert r["state"] in PLAN["reference"]["states"] and r["strength"] in PLAN["reference"]["strength"]
            uid = (r["task"], r["query"], r["endpoint"])
            assert uid not in secondary
            secondary[uid] = r
    main = read(HERE / "comparison.json")["rows"]
    paired, alternative = {}, []
    for r in main:
        uid = r["task"], r["query"], r["endpoint"]
        if uid not in secondary:
            alternative.append(r)
            continue
        s = secondary[uid]
        paired[uid] = {"task": uid[0], "query": uid[1], "endpoint": uid[2], "primary_state": r["reference"],
                       "repeat_state": s["state"], "primary_strength": r["strength"], "repeat_strength": s["strength"],
                       "common_witnesses": sorted(set(s["witness_events"]) & set(r["reference_events"]))}
        alternative.append({**r, "reference": s["state"], "strength": s["strength"]})
    assert len(paired) == 8
    rows = list(paired.values())
    exact = [sum(r["primary_state"] == r["repeat_state"] for r in rows), len(rows)]
    target = HERE / "repeat_agreement.json"
    put(target, {"states_agree": exact, "rows": rows, "repeat_states_sensitivity": breakdown(alternative),
                 "scope": "Each reader used the first task originally assigned to the other reader. Secondary substitution in the sensitivity only. The primary reference and six-case analysis remain unchanged."})
    lib.lock("repeat_agreement", [Path(__file__), target, HERE / "comparison.lock.json", *files])
    print("cross-reader state agreement", exact, flush=True)


if __name__ == "__main__":
    main()
