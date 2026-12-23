"""Recheck frozen packets and raw receipts without reading any reference or running any model."""
from collections import Counter
from run_effect import HERE,V1,V3,ARMS,verify,load,assign,job,full,packet_spec,write,sha,native,lock


def main():
    for name in ["design","generation","score_inputs","predictions"]:verify(HERE/(name+".lock.json"))
    pos=load(HERE/"positions.json")
    prior=pos["all_tasks"];idx=pos["gen"];scores=load(HERE/"score_index.json")
    assert len([r for r in prior if r["selected_pair"]==r["coverage_pair"]])==20
    for g in idx:
        d=load(V3/"pools/generation"/(g["task_id"]+".json")); mp={t["trajectory_id"]:t for t in d["support_pool"]}
        packet=load(HERE/"gen_inputs"/(g["gen_id"]+".json"));assert packet["input"]==packet_spec(d)
        assert packet["instruction"]==native.GEN+" "+native.VARIANT["direct"]
        for n,example in enumerate(packet["support"],1):
            alias="example"+str(n);record=g["example_aliases"][alias]
            complete,tab=full(mp[record["source_trace"]],alias,"e")
            assert example==complete and tab==record["event_mapping"]
        assert assign(packet)==(g["gen_id"],g["wire_bytes"]);job("gen",g["gen_id"])
    for task in sorted({r["task_id"] for r in idx}):
        a,b=[load(HERE/"gen_inputs"/(r["gen_id"]+".json")) for r in idx if r["task_id"]==task]
        assert a["input"]==b["input"] and a["instruction"]==b["instruction"] and a["support"][0]==b["support"][0] and a["support"][1]!=b["support"][1]
    counter=Counter();phase_totals={}
    for r in scores:
        d=load(V1/"tool/scoring"/(r["task_id"]+".json"));q=next(q for q in d["queries"] if q["trajectory_id"]==r["source_query"])
        masked,evt=full(q,"current","v");packet=load(HERE/"score_inputs"/(r["score_id"]+".json"))
        assert packet["queries"]==[masked] and r["query_event_aliases"]==evt and packet["instruction"]==native.JUDGE
        assert packet["rubric"]==job("gen",r["gen_id"])["criteria"] and assign(packet)==(r["score_id"],r["wire_bytes"])
        assert len(job("score",r["score_id"])["judgments"])==2
    for arm in ARMS:
        arm_counts={}
        for phase,rows in [("gen",idx),("score",scores)]:
            local=[r for r in rows if r["arm"]==arm]
            hs={r[phase+"_id"] for r in local}
            tries=[load(f) for h in hs for f in (HERE/"attempts"/phase/h).glob("*.json")]
            tokens=Counter()
            for t in tries:tokens.update(t.get("usage",{}))
            arm_counts[phase]={"logical":len(local),"physical_unique":len(hs),"tries":len(tries),"unknown_usage":sum(not t.get("usage") for t in tries),
                               "reported_tokens":dict(tokens),"wire_sum_over_logical":sum(r["wire_bytes"] for r in local)}
            counter.update(tokens)
        phase_totals[arm]=arm_counts
    assert len({p["score_id"] for p in scores})==8 and len({g["gen_id"] for g in idx})==4
    per=load(HERE/"costs.json")
    sum_ph=Counter()
    for d in per.values():sum_ph.update(d["provider_tokens"])
    assert counter==sum_ph
    out={"predictions_sha256":sha(HERE/"predictions.lock.json"),"per_arm":phase_totals,"total_observed_provider_tokens":dict(counter),
         "distinct_generations":4,"distinct_query_calls":8,"total_logical_judgment_rows":16,"unrun_concordant_tasks":20,
         "cost_note":"Counts include retry attempts with available provider usage. Cached input tokens are included in input_tokens; currency charge unavailable. No calls made by verification."}
    write(HERE/"verified_costs.json",out)
    lock(HERE/"verified_costs.lock.json",[HERE/"predictions.lock.json",HERE/"verified_costs.json",HERE/"verify_predictions.py"])
    print(out)
if __name__=="__main__":main()
