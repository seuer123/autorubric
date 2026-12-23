"""Prepare outcome-free ORO Support and separately frozen native budget references."""

from hashlib import sha256
import json
from pathlib import Path
import sys

import duckdb

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent / "oro_study"
CENSUS = HERE.parent / "oro_error_census"
sys.path.insert(0, str(LEGACY))

from expanded import blob_sha, stable, wire
from materials import collect, data_file, projection, read
from select_cases import choose, describe


def read_track(db, asset, task, source):
    steps,=db.execute("""
        SELECT list_transform(steps,s -> struct_pack(step_id:=s.step_id,source:=s.source,message:=s.message,
                calls:=list_transform(s.tool_calls,c -> struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),
                receipts:=list_transform(s.observation_results,o -> struct_pack(id:=o.source_call_id,body:=o.content))))
        FROM read_parquet(?) WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=?
    """, [str(asset),task,source["episode"],source["agent"],source["agent_version"],source["run_id"]]).fetchone()
    unordered=[(r["id"],r["body"]) for s in steps for r in (s["receipts"] or [])]
    assert all(cid and body for cid,body in unordered) and len({cid for cid,_ in unordered})==len(unordered)
    return collect(steps)


def roster():
    data=read(CENSUS/"recovery_roles.json")
    controls=read(CENSUS/"control_nominations.json")
    assert controls["role_sha256"]==blob_sha(CENSUS/"recovery_roles.json")
    rows={}
    for item in data["tasks"]:
        task=item["task"]
        held=[("over_budget",item["Q"])]
        if task in controls["tasks"]:
            held.append(("in_budget",controls["tasks"][task]["Q_compliant"]))
        for _,q in held:
            assert all(q["agent"]!=r["agent"] and set(q["models_observed"]).isdisjoint(r["models_observed"])
                       for r in item["eligible_support_pool"])
        rows[task]={"supports":item["eligible_support_pool"],"held":held}
    return rows


def choose_only():
    asset=data_file()
    selected={}
    cost={}
    with duckdb.connect() as db:
        for task,cell in roster().items():
            sources={}
            specs={}
            total=0
            seen=set()
            for i,identity in enumerate(cell["supports"],1):
                events,activity=read_track(db,asset,task,identity)
                ident=sha256(wire(events)).hexdigest()
                assert ident==identity["visible_sha256"]
                if ident in seen:
                    continue
                seen.add(ident)
                view,_=projection(events,activity,"historical_1")
                byte_count=len(wire(view))
                assert byte_count==identity["projected_bytes"]
                total+=byte_count
                s=f"S{i:02d}"
                sources[s]=identity
                specs[s]=describe(events,activity)
            select=choose(task,specs,sources)
            selected[task]={"roles":sources,"choices":select}
            cost[task]={"pool_size":len(sources),"selected_pair_count":len(select["pairs"]),"projection_bytes":total}
    stable(HERE/"selection.json",selected)
    stable(HERE/"selection_cost.json",cost)
    print([(task,c["choices"]["coverage"]["pair"],c["choices"]["evidence"]["pair"],c["choices"]["evidence"]["rank"]) for task,c in selected.items()])
    return selected


if __name__=="__main__":
    choose_only()
