"""Read the registered ORO source without crossing the Support/Query role boundary."""

from collections import Counter
from hashlib import file_digest, sha256
import json
from pathlib import Path
import sys
import time

import duckdb

from register import DEVELOPMENT, EXP, HERE, ORO, digest, put

sys.path.insert(0, str(DEVELOPMENT))
from expanded import ALIASES, wire
from materials import CACHE, collect, projection
from select_cases import choose, describe


def read(path):
    return json.loads(path.read_bytes())


def registered():
    lock = read(HERE/"registration.lock.json")
    assert all(digest(HERE/k) == v for k,v in lock["files"].items())
    plan = read(HERE/"protocol.json")
    assert all(digest(EXP/k) == v for k,v in plan["frozen_inputs"].items())
    return plan, read(HERE/"roster.json")["tasks"]


def assets():
    spec = read(ORO/"trace_manifest.json")
    result = {}
    for entry in spec["files"]:
        path = CACHE/entry["path"]
        with path.open("rb") as opened:
            assert file_digest(opened,"sha256").hexdigest()==entry["sha256"]
        assert path.stat().st_size==entry["bytes"]
        result[entry["table"]]=path
    return result


def native(db, asset, task, who):
    row=db.execute("""
        SELECT list_transform(steps,s -> struct_pack(
            step_id := s.step_id, source := s.source, message := s.message,
            calls := list_transform(s.tool_calls,c -> struct_pack(id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
            receipts := list_transform(s.observation_results,o -> struct_pack(id := o.source_call_id, body := o.content))
        )) FROM read_parquet(?)
        WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=? AND track='environment'
    """,[str(asset),task,who["episode"],who["agent"],who["agent_version"],who["run_id"]]).fetchall()
    steps,=row
    event_rows=steps[0]
    assert event_rows
    assert all(o["id"] and o["body"] for s in event_rows for o in s["receipts"] or [])
    ev, activity=collect(event_rows)
    assert {"user","tool"}<={x[1] for x in ev}
    return ev,activity


def support_pool(db, asset, row, rejected):
    q=row["held_out_query"]
    chosen=list(row["support_pool"])
    present={r["episode"] for r in chosen}
    task=row["task"]
    records=db.execute("""
        SELECT episode_result_id, agent_id, agent_version_id, eval_run_id,
               list(DISTINCT lower(trim(t.model_name))) FILTER (WHERE t.source='agent' AND t.model_name IS NOT NULL)
        FROM read_parquet(?), unnest(steps) AS s(t)
        WHERE task_id=? GROUP BY ALL
    """,[str(asset),task]).fetchall()
    for episode, agent, version, run, models in sorted(records):
        if episode in present:
            continue
        if episode==q["episode"] or agent==q["agent"]:
            rejected["heldout_agent_or_run"]+=1
            continue
        family=sorted({ALIASES.get(m,m) for m in models or [] if m})
        if len(family)!=1:
            rejected["without_one_observed_model"]+=1
            continue
        if family==q["models_observed"]:
            rejected["heldout_model"]+=1
            continue
        chosen.append({"episode":episode,"agent":agent,"agent_version":version,"run_id":run,"models_observed":family})
    assert len(chosen)==len({r["episode"] for r in chosen})
    assert all(q["episode"]!=r["episode"] and q["agent"]!=r["agent"] and
               set(q["models_observed"]).isdisjoint(r["models_observed"]) for r in chosen)
    return chosen


def prepare():
    plan, rows=registered()
    archive=assets()
    source_bytes=read(ORO/"trace_manifest.json")["files"]
    out={}; timing={}
    with duckdb.connect() as db:
        for row in rows:
            task=row["task"]
            rejected=Counter()
            started=time.process_time_ns()
            source=support_pool(db,archive["inference_trajectories"],row,rejected)
            features={}; traces={}; seen=set()
            sum_bytes=0; event_count=0
            for i, who in enumerate(source,1):
                try:
                    events,activity=native(db,archive["trajectories"],task,who)
                    view,omissions=projection(events,activity,"historical_1")
                except (ValueError, KeyError, AssertionError):
                    rejected["failed_source_receipt_linkage"]+=1
                    continue
                size=len(wire(view))
                if size>plan["limits"]["projected_track_bytes"]:
                    rejected["projected_trace_byte_limit"]+=1
                    continue
                visible=sha256(wire(events)).hexdigest()
                if visible in seen:
                    rejected["visible_duplicate"]+=1
                    continue
                seen.add(visible)
                slot=f"S{i:02d}"
                traces[slot]={"identity":who,"visible_sha256":visible,"projection_bytes":size,"omissions":omissions}
                features[slot]=describe(events,activity)
                sum_bytes+=size
                event_count+=len(events)
            project_stop=time.process_time_ns()
            identities={k:v["identity"] for k,v in traces.items()}
            records=list(identities.values())
            pair_count=sum(x["agent"]!=y["agent"] and x["models_observed"]!=y["models_observed"]
                           for i,x in enumerate(records) for y in records[i+1:])
            chosen=choose(task,features,identities) if len(records)>=3 and pair_count>=2 else None
            if chosen:
                assert pair_count==len(chosen["pairs"])
            timing[task]={"common_fetched_archive_bytes":sum(x["bytes"] for x in source_bytes),
                          "common_pool_projection_bytes":sum_bytes,"visible_events":event_count,"eligible_pairs":pair_count,
                          "preprocess_cpu_ns":project_stop-started,"selector_joint_cpu_ns":time.process_time_ns()-project_stop}
            out[task]={"tracks":traces,"choice":chosen,"rejected":dict(rejected)}
    stable={"scope":"Only registered 12 Support partitions were opened here. The Query actor and model were excluded before any environment steps were read. Complete common candidate pools and exhausted pair search are shared between arms.",
            "tasks":out, "total_eligible_supports":sum(len(x["tracks"]) for x in out.values()),
            "total_eligible_pairs":sum(len(x["choice"]["pairs"]) for x in out.values() if x["choice"]),
            "tasks_with_selection_change":[t for t,x in out.items() if x["choice"] and x["choice"]["changed"]],
            "ineligible_tasks":[t for t,x in out.items() if not x["choice"]]}
    put(HERE/"selection.json",stable)
    if not (HERE/"selection_costs.json").exists():
        put(HERE/"selection_costs.json", {"downloads_this_stage":0, "reused_archives":source_bytes, "by_task":timing})
    print({k:v for k,v in stable.items() if k not in ("scope","tasks")},flush=True)


if __name__=="__main__":
    prepare()
