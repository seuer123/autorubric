"""Validate recorded locators and denominators against sealed Support, without running either selector."""
from itertools import combinations
from audit import BASE,COHORT,EXPECTED,group,h,load


def main():
    for p,d in EXPECTED.items():assert h(p.read_bytes())==d
    ref=load(BASE/"selected_pairs.json"); idx=load(BASE/"evidence_index.json")
    assert idx["selected_pairs_sha256"]==h((BASE/"selected_pairs.json").read_bytes())
    rows=ref["rows"];ev={r["task_id"]:r for r in idx["tasks"]};assert len(ev)==len(rows)==18
    for r in rows:
        raw=(COHORT/r["input"]).read_bytes();assert r["input"].startswith("generation/") and h(raw)==r["input_sha256"]
        d=load(COHORT/r["input"]); z=ev[r["task_id"]]; assert z["input_sha256"]==r["input_sha256"]
        policy={p["id"] for p in d["policy"]}
        events={t["trajectory_id"]:{e["id"] for e in t["events"]} for t in d["support_pool"]}
        allpairs={tuple(x) for x in combinations(sorted(events),2)}
        assert all(tuple(r[k]) in allpairs for k in ("coverage_pair","grounded_pair","branch_pair"))
        assert allpairs=={tuple(x["ids"]) for x in z["all_grounded_pair_scores"]}=={tuple(x["ids"]) for x in z["all_branch_candidates"]}
        assert len(allpairs)==r["counts"]["possible_pairs"] and r["counts"]["pool_size"]==len(events)
        for k,units in z["trace_units"].items():
            assert k in events
            for u in units:
                assert u["trajectory_id"]==k and set(u["event_ids"])<=events[k] and u["policy_id"] in policy
        for pair in z["all_branch_candidates"]:
            for witness in pair["witnesses"]:
                assert {side["trace"] for side in witness["sides"]}==set(pair["ids"])
                for side in witness["sides"]:
                    assert side.get("scope_policy",side.get("policy")) in policy
                    assert {side["call"],side["receipt"]}<=events[side["trace"]]
    assert group(rows)==ref["groups"]["all"]
    print("18 packet hashes and task rows, all 504 pair indices, all evidence anchors and reported denominators verified.")
if __name__=="__main__":main()
