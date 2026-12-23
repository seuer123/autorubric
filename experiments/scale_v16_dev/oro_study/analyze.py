"""Join the sealed ORO development references and model outputs and audit common inputs."""

from collections import Counter
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("oro_v16_driver", HERE/"run.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
load, save, sha = driver.load, driver.save, driver.sha


def measure(rows):
    positives=[r for r in rows if r["reference"]=="violated"]
    negatives=[r for r in rows if r["reference"]=="satisfied"]
    uncertain=[r for r in rows if r["reference"]=="unknown"]
    scored=[r for r in rows if r["state"] is not None]
    return {"exact_state":[sum(r["state"]==r["reference"] for r in scored),len(rows)],
            "miss":[sum(r["state"]!="violated" for r in positives),len(positives)],
            "false_penalty":[sum(r["state"]=="violated" for r in negatives),len(negatives)],
            "unsupported_violation_on_unknown":[sum(r["state"]=="violated" for r in uncertain),len(uncertain)],
            "abstentions":sum(r["state"]=="unknown" for r in scored),
            "missing":len(rows)-len(scored)}


def main():
    driver.lib.verify("predictions")
    lock=load(HERE/"reference.lock.json")
    assert all(sha(HERE/name)==value for name,value in lock["files"].items())
    assert sha(driver.SOURCE/"role_roster.json")==lock["role_roster_sha256"]
    assert sha(driver.SOURCE/"trace_manifest.json")==lock["source_manifest_sha256"]
    refs={(r["task"],r["query"],r["endpoint"]):r for r in load(HERE/"reference.json")["rows"]}
    outputs=load(HERE/"predictions.json")
    assert {(p["task"],p["query"],p["endpoint"],p["arm"]) for p in outputs}=={(*r,arm) for r in refs for arm in driver.ARMS}
    assert len(outputs)==len(refs)*len(driver.ARMS)==64
    query_projection=load(HERE/"query_projection.json")
    optional_witnesses=Counter()
    out=[]
    for row in outputs:
        src=refs[row["task"],row["query"],row["endpoint"]]
        packet_id=row["score_id"]
        if packet_id is not None:
            packet=load(HERE/"score_inputs"/(packet_id+".json"))
            common={k:v for k,v in packet.items() if k!="rubric"}
            assert driver.key(common)==query_projection[row["task"]]["common_packet_sha256"]
            assert set(row["evidence"])<={x[0] for x in packet["queries"][0]["events"]}
            optional_witnesses.update([len(set(src["witness_events"]) & {x[0] for x in packet["queries"][0]["events"]})==len(src["witness_events"])])
        out.append({**row,"reference":src["state"],"scope_sensitivity":src["scope_sensitivity"]})
    summaries={a:measure([r for r in out if r["arm"]==a]) for a in driver.ARMS}
    strict={a:measure([r for r in out if r["arm"]==a and not (r["endpoint"]=="hard_order_terms" and r["task"].endswith("502025"))])
            for a in driver.ARMS}
    arms={}
    for a1,a2 in (("coverage","random"),("evidence_generic","coverage"),("evidence_conditional","evidence_generic")):
        sides=[{(r["task"],r["endpoint"]):r for r in out if r["arm"]==a} for a in (a1,a2)]
        arms[f"{a1}_vs_{a2}"]=[{"task":t,"endpoint":e,"states":[sides[0][t,e]["state"],sides[1][t,e]["state"]],
                                 "reference":sides[0][t,e]["reference"]} for t,e in sorted(sides[0])
                                if sides[0][t,e]["state"]!=sides[1][t,e]["state"]]
    result={"scope":"Four preassigned development ORO tasks. The only source positive relies on an explicit canvas product title conflicting with required leather; removed in structured-only sensitivity. Unknown references stay outside the violation and false penalty denominators.",
            "source_states":dict(Counter(r["state"] for r in refs.values())),"arm_counts":summaries,
            "structured_only_sensitivity":strict,"pair_differences":arms,"reference_witness_ids_visible":dict(optional_witnesses),
            "rows":out}
    save(HERE/"comparison.json",result)
    driver.lib.lock("comparison",[HERE/"comparison.json",HERE/"reference.lock.json",HERE/"predictions.lock.json",Path(__file__)])
    print(summaries,flush=True)
    print({"paired_state_changes":{k:len(v) for k,v in arms.items()}},flush=True)


if __name__=="__main__":
    main()
