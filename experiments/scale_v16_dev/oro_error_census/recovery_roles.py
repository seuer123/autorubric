"""Build a separate development cohort of exact-source over-budget Query cases."""

from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import sys

import duckdb

from scan import CACHE, HERE, SOURCE, read, sha, stable

STUDY = HERE.parent / "oro_study"
sys.path.insert(0, str(STUDY))
from expanded import ALIASES, MAX_PROJECTED_TRACE_BYTES, wire
from materials import collect, projection

# All later user messages in the nominated traces were manually checked in
# source order. None increases or releases the stated numerical budget.
REVIEWED = set(range(16))


def audit():
    candidates = read(HERE / "candidates.json")
    nominations = candidates["candidates"]
    assert len(nominations) == len(REVIEWED)
    tasks = sorted({r["task"] for r in nominations})
    assert len(tasks) == 8 and all(r["potential_over_budget"] and not r["potential_out_of_stock"] for r in nominations)
    roster = read(SOURCE / "role_roster.json")
    assert not set(tasks) & {r["task"] for r in roster["tasks"]}
    files = {r["table"]: r for r in read(SOURCE / "trace_manifest.json")["files"]}
    for row in files.values():
        assert sha(CACHE / row["path"]) == row["sha256"]
    with duckdb.connect() as db:
        inference = db.execute("""
            SELECT task_id,episode_result_id,agent_id,agent_version_id,eval_run_id,
                list(DISTINCT lower(trim(a.model_name))) FILTER (WHERE a.source='agent' AND a.model_name IS NOT NULL)
            FROM read_parquet(?),unnest(steps) t(a)
            WHERE task_id IN (SELECT unnest(?)) GROUP BY ALL
        """, [str(CACHE / files["inference_trajectories"]["path"]), tasks]).fetchall()
        env = db.execute("""
            SELECT task_id, episode_result_id, agent_id, list_transform(steps, step -> struct_pack(
                step_id := step.step_id, source := step.source, message := step.message,
                calls := list_transform(step.tool_calls, c -> struct_pack(id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
                receipts := list_transform(step.observation_results, r -> struct_pack(id := r.source_call_id, body := r.content))))
            FROM read_parquet(?) WHERE task_id IN (SELECT unnest(?))
        """, [str(CACHE / files["trajectories"]["path"]), tasks]).fetchall()
    assert len(env) == len(tasks)*20
    known = {}
    for task, eid, agent, version, run, models in inference:
        canonical = sorted({ALIASES.get(n,n) for n in models or [] if n})
        if len(canonical)==1:
            assert eid not in known
            known[eid]=(task, agent, version, run, canonical)
    inventory = defaultdict(dict)
    for task, eid, agent, steps in env:
        info = known.get(eid)
        if info is None:
            continue
        assert info[:2]==(task,agent)
        if any(not receipt.get("body") for step in steps for receipt in step["receipts"] or []):
            continue
        try:
            events, action=collect(steps)
        except (KeyError,ValueError,AssertionError):
            continue
        if not {"user","tool"} <= {r[1] for r in events}:
            continue
        view,_=projection(events,action,"historical_1")
        size=len(wire(view))
        if size>MAX_PROJECTED_TRACE_BYTES:
            continue
        inventory[task][eid]={"episode":eid,"agent":agent,"agent_version":info[2],"run_id":info[3],"models_observed":info[4],
                              "visible_sha256":sha256(wire(events)).hexdigest(),"projected_bytes":size}
    candidates_by_task=defaultdict(list)
    for r in nominations:
        candidates_by_task[r["task"]].append(r)
    qualified=[]
    nonqualified={}
    for task, cases in sorted(candidates_by_task.items()):
        histories=inventory[task]
        possible=[]
        for label in cases:
            query=histories.get(label["episode"])
            if not query:
                continue
            available=sorted((item for item in histories.values() if item["agent"]!=query["agent"] and
                              item["models_observed"]!=query["models_observed"] and item["visible_sha256"]!=query["visible_sha256"]),
                             key=lambda row:sha256(f'positive-diagnostic-support:{task}:{row["episode"]}'.encode()).hexdigest())
            possible_pairs=sum(x["agent"]!=y["agent"] and x["models_observed"]!=y["models_observed"] for x,y in combinations(available,2))
            support=next((x for x in combinations(available,3) if len({y["agent"] for y in x})==len({y['visible_sha256'] for y in x})==3
                          and len({tuple(y["models_observed"]) for y in x})>=2),None)
            if support:
                assert possible_pairs>=2
                possible.append((query, list(support), label, available))
        if not possible:
            nonqualified[task]={"strict_positive_query_candidates":sum(r["episode"] in histories for r in cases),
                                "single_model_groups_after_projection":sorted({row['models_observed'][0] for row in histories.values()})}
            continue
        query,support,label,pool=min(possible,key=lambda x:sha256(f'positive-diagnostic-query:{task}:{x[0]["episode"]}'.encode()).hexdigest())
        qualified.append({"task":task,"Q":query,"S_minimum_sample":support,"eligible_support_pool":pool,
                          "query_reference":{"state":"violated","endpoint":"budget","call_step":label["call_step"],
                                             "latest_budget_step":int(label["budget_match"][0]),"receipt_step":label["receipt_step"],
                                             "budget_php":label["budget_match"][1],"price_php":label["actual_price"]}})
    result={"scope":"Explicitly error-enriched developmental cohort, built from only tasks not admitted to the prior four-distinct-model register. Each chosen Query has one independently isolated source model. Supports include at least three separate episodes and agents from at least two other single model families; only cross-model pairs are permitted. Content and receipt checks are deterministic. Not a prevalence estimate or new formal test cohort.",
            "screen_sha256":sha(HERE/"candidates.json"),"verified_natural_over_budget_episodes":len(REVIEWED),
            "verified_over_budget_tasks":len(tasks),"task_count_with_model_isolated_selection":len(qualified),
            "tasks":qualified,"excluded_tasks":nonqualified}
    stable(HERE/"recovery_roles.json",result)
    print("positive roles",result["task_count_with_model_isolated_selection"],"excluded",list(nonqualified),flush=True)
    for r in qualified:
        print(r["task"],len(r["eligible_support_pool"]),r["Q"]["models_observed"],r["query_reference"])


if __name__=="__main__":audit()
