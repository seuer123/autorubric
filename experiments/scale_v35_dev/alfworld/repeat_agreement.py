"""Read only the prespecified cross-study repeat and leave all primary labels intact."""

from pathlib import Path

from analyze import summarize
from register import ENDPOINT, HERE, digest, put, read
from trial import activate, lib


def main():
    activate()
    lib.verify("comparison")
    plan_file = HERE / "repeat_plan.json"
    plan = read(plan_file)
    alternatives, bound = {}, [plan_file]
    for person, shard in plan["assignments"].items():
        task = plan["selected"][shard]
        source = HERE / f"query_{shard}" / f"{task}.json"
        folder = HERE / f"repeat_{person}"
        ref_file, proof_file = folder / "reference.json", folder / "reference.lock.json"
        proof, ref, q = map(read, (proof_file, ref_file, source))
        assert proof["repeat_plan_sha256"] == digest(plan_file)
        assert digest(source) == plan["query_sha256"][shard]
        assert proof.get("query_file_sha256", proof.get("query_sha256")) == digest(source)
        if "files" in proof:
            assert {name: digest(folder / name) for name in proof["files"]} == proof["files"]
        else:
            assert proof["reference_sha256"] == digest(ref_file)
            assert proof["verify_sha256"] == digest(folder / "verify.py")
        row, = ref["rows"]
        assert row["task"] == task and row["query"] == q["query"] and row["endpoint"] == ENDPOINT
        assert row["state"] in {"satisfied", "violated", "unknown", "not_applicable"}
        assert set(row["witness_events"]) <= {e[0] for e in q["view"]["events"]}
        alternatives[task] = row
        bound.extend((ref_file, proof_file, source))
    primary = read(HERE / "comparison.json")["rows"]
    paired, alt = {}, []
    for row in primary:
        task = row["task"]
        ref = alternatives.get(task)
        if not ref:
            alt.append(row)
            continue
        paired[task] = {"task": task, "primary": row["reference"], "repeat": ref["state"],
                        "primary_strength": row["strength"], "repeat_strength": ref["strength"],
                        "common_witnesses": sorted(set(row["reference_witnesses"]) & set(ref["witness_events"]))}
        alt.append({**row, "reference": ref["state"], "strength": ref["strength"]})
    assert len(paired) == 2
    cross = [sum(r["primary"] == r["repeat"] for r in paired.values()), len(paired)]
    out = HERE / "repeat_agreement.json"
    put(out, {"state_agreement": cross, "pairs": paired, "secondary_metrics": summarize(alt),
              "scope": "Blind cross-read on the first case of each preregistered shard; primary reference unchanged."})
    lib.lock("repeat_agreement", [Path(__file__), HERE / "comparison.lock.json", out, *bound])
    print("repeat state agreement", cross)


if __name__ == "__main__":
    main()
