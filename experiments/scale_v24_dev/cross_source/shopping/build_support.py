"""Reapply ORO v18's frozen source projection and selector to v24's six task-local Support pools."""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[2]
OLD = EXP / "scale_v18_dev/oro_prospective"
sys.dont_write_bytecode = True
sys.path.insert(0, str(OLD))
import source as src


def read(path):
    return json.loads(path.read_bytes())


def file_sha(path):
    return sha256(path.read_bytes()).hexdigest()


def store(path, data):
    b = (json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    if path.exists() or "--verify" in sys.argv:
        assert path.read_bytes() == b, path
    else:
        path.write_bytes(b)


def task_output(db, assets, row, cap, held_episodes, all_actors, all_models):
    task, q = row["task"], row["held_out_query"]
    rejected = Counter()
    t0 = time.process_time_ns()
    pool = src.support_pool(db, assets["inference_trajectories"], row, rejected)
    # Global exclusions are quantified with metadata only, never applied in place
    # of the registered within-task isolation specific to this ORO replication.
    global_remaining = [r for r in pool if r["agent"] not in all_actors
                        and all_models.isdisjoint(r["models_observed"])]
    views, features, tracks, seen, exclusions = {}, {}, {}, set(), []
    sum_bytes, n_events = 0, 0
    for i, who in enumerate(pool, 1):
        assert who["episode"] not in held_episodes
        assert who["agent"] != q["agent"] and set(who["models_observed"]).isdisjoint(q["models_observed"])
        assert len(who["models_observed"]) == 1
        try:
            ev, activity = src.native(db, assets["trajectories"], task, who)
            view, omissions = src.projection(ev, activity, "historical_1")
        except (ValueError, KeyError, AssertionError) as err:
            rejected["failed_source_receipt_linkage"] += 1
            exclusions.append(dict(episode=who["episode"],reason="receipt_linkage",error=repr(err)))
            continue
        size = len(src.wire(view))
        if size > cap:
            rejected["projected_trace_byte_limit"] += 1
            exclusions.append(dict(episode=who["episode"],reason="byte_limit",bytes=size))
            continue
        visible = sha256(src.wire(ev)).hexdigest()
        if visible in seen:
            rejected["visible_duplicate"] += 1
            exclusions.append(dict(episode=who["episode"],reason="duplicate_visible",sha256=visible))
            continue
        seen.add(visible)
        slot = f"S{i:02d}"
        views[slot] = {"id":slot, "events":view["events"]}
        tracks[slot] = dict(identity=who, visible_sha256=visible, projection_bytes=size, omissions=omissions,
                            projected_events_sha256=sha256(src.wire(view["events"])).hexdigest())
        features[slot] = src.describe(ev, activity)
        sum_bytes += size
        n_events += len(ev)
    t1 = time.process_time_ns()
    identities = {slot:who["identity"] for slot,who in tracks.items()}
    safe_pairs = [(a,b) for (a,x),(b,y) in combinations(identities.items(),2)
                  if x["agent"]!=y["agent"] and set(x["models_observed"]).isdisjoint(y["models_observed"])]
    option = src.choose(task,features,identities) if len(identities)>=3 and len(safe_pairs)>=2 else None
    t2 = time.process_time_ns()
    chosen = {k:(option[k]["pair"] if option else []) for k in ("random","coverage","evidence")}
    if option:
        assert {tuple(r["pair"]) for r in option["pairs"]} == {tuple(sorted(r)) for r in safe_pairs}
    chosen.update(pool_count=len(identities),eligible_pairs=len(safe_pairs),changed=option["changed"] if option else None,
                  missing_reason=None if option else "insufficient eligible cross-model pairs or candidates")
    union = sorted(set(chosen["random"]+chosen["coverage"]+chosen["evidence"]))
    detail = dict(tracks=tracks,all_choices=option,metadata_candidates=len(pool),rejected=dict(rejected),exclusions=exclusions,
                  query_identity_metadata_only={"episode":q["episode"],"agent":q["agent"],"models_observed":q["models_observed"]},
                  global_exclusion_metadata_only={"episodes":len(global_remaining),"distinct_model_signatures":len({tuple(r["models_observed"]) for r in global_remaining})})
    timing = dict(common_pool_projection_bytes=sum_bytes,visible_events=n_events,eligible_pairs=len(safe_pairs),
                  preprocess_cpu_ns=t1-t0,selector_joint_cpu_ns=t2-t1)
    return chosen,{slot:views[slot] for slot in union},detail,timing


def main():
    for name,expected in read(HERE.parent/"registration.lock.json").items():
        assert file_sha(EXP/name) == expected
    src.registered()  # immutable v18 contracts, metadata only
    plan=read(HERE/"protocol.json")
    cap=plan["limits"]["projected_track_bytes"];assert cap==73000
    rows=read(HERE/"roster.json")["tasks"];assert len(rows)==6
    t0=time.monotonic_ns()
    assets=src.assets()
    source_files=read(src.ORO/"trace_manifest.json")["files"]
    source_bytes=sum(r["bytes"] for r in source_files)
    episodes={r["held_out_query"]["episode"] for r in rows}
    authors={r["held_out_query"]["agent"] for r in rows}
    sig={v for r in rows for v in r["held_out_query"]["models_observed"]}
    choices,output,provenance,timing={},{},{},{}
    with src.duckdb.connect() as db:
        for row in rows:
            task=row["task"];choices[task],output[task],provenance[task],timing[task]=task_output(db,assets,row,cap,episodes,authors,sig)
            timing[task]["common_fetched_archive_bytes"]=source_bytes
    totals=dict(tasks=len(rows),pool_roles=sum(v["pool_count"] for v in choices.values()),
                eligible_pairs=sum(v["eligible_pairs"] for v in choices.values()),exported_roles=sum(map(len,output.values())),
                changed=sum(v["changed"] is True for v in choices.values()),ineligible=[t for t,v in choices.items() if v["missing_reason"]],
                excluded_counts=dict(sum((Counter(v["rejected"]) for v in provenance.values()),Counter())),
                source_bytes=source_bytes,query_bodies_decoded=0,grade_fields_decoded=0,network_bytes=0,model_calls=0)
    store(HERE/"supports.json",output);store(HERE/"selection.json",dict(tasks=choices,totals=totals))
    store(HERE/"support_sources.json",dict(tasks=provenance,original_assets=source_files,
          role_scope="Held-out actor and all observed canonical model identities of the same task are removed before reading any environment trace. No registered Query episode from any task may enter this reader. Across tasks actor/model families may recur."))
    cpath=HERE/"selection_costs.json"
    if not cpath.exists() and "--verify" not in sys.argv:
        store(cpath,dict(totals=totals,by_task=timing,elapsed_ms=(time.monotonic_ns()-t0)/1e6,downloads_this_stage=0,
                         scope="All arms share preparation/selector time. Archive byte count is counted once physically; each task references those same assets."))
    else:
        c=read(cpath);assert c["totals"]==totals
        for t in choices:
            for k in ("common_pool_projection_bytes","visible_events","eligible_pairs","common_fetched_archive_bytes"):
                assert timing[t][k]==c["by_task"][t][k]
    paths=[HERE/f for f in ("build_support.py","roster.json","protocol.json","supports.json","selection.json","support_sources.json","selection_costs.json")]
    paths.extend([HERE.parent/"registration.lock.json",OLD/"source.py",OLD/"registration.lock.json",src.ORO/"trace_manifest.json",src.DEVELOPMENT/"expanded.py",
                  src.DEVELOPMENT/"materials.py",src.DEVELOPMENT/"select_cases.py"])
    store(HERE/"support.lock.json",{"files":{str(p.relative_to(EXP)):file_sha(p) for p in paths}})
    print(totals,file_sha(HERE/"support.lock.json"),flush=True)


if __name__=="__main__":
    main()
