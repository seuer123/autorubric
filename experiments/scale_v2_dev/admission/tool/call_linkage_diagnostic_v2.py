"""Disambiguate a combined strict tool-ID integrity check; no text, arguments or labels are emitted."""
from collections import defaultdict
import argparse
import sys
from audit import BASE, V1, allowed_records, encode, hfile, read, seal, sha, tfp, v1, visible_messages


def trace_checks(record):
    live={}
    done=set()
    flags=dict(no_duplicate_active_call_id=True,
               no_completed_call_id_reuse=True,
               reply_names_match_active_call=True,
               every_reply_has_one_active_call=True,
               all_calls_return_before_end=True,
               every_original_call_has_nonempty_string_id=True,
               every_normalized_call_has_dictionary_arguments=True)
    for msg in record["traj"]:
        for call in (msg.get("tool_calls") or []):
            key=call.get("id")
            flags["every_original_call_has_nonempty_string_id"] &= isinstance(key,str) and bool(key)
            flags["no_duplicate_active_call_id"] &= key not in live
            flags["no_completed_call_id_reuse"] &= key not in done
            live[key]=call["function"]["name"]
        if msg.get("role")=="tool":
            key=msg.get("tool_call_id")
            flags["every_reply_has_one_active_call"] &= key in live
            flags["reply_names_match_active_call"] &= key in live and live[key]==msg.get("name")
            live.pop(key,None)
            done.add(key)
    flags["all_calls_return_before_end"] = not live
    events=v1.without_origin_fields(record["traj"])
    flags["every_normalized_call_has_dictionary_arguments"]=all(isinstance(e["arguments"],dict) for e in events if "arguments" in e)
    return tfp(events),flags


def main(cache):
    assert hfile(BASE/"structure.json")=="bf1bfc26ad26dbfc25ff42aed2cc713bd785c7fc63105d9dd5a8419e04a810fd"
    assert hfile(BASE/"call_linkage_diagnostic_v2.py")==read(BASE/"linkage_protocol_freeze_v2.json")["supplemental_code_sha256"]
    structure=read(BASE/"structure.json")
    files={h:n for n,h in structure["input_hashes"]["official_archives"].items()}
    tasks=structure["rows"]
    locations=defaultdict(dict)
    for t in tasks:
        # Order the fingerprints by their registered role, preserving the source archive order within role.
        cursors={k:iter(t[k+"_trace_hashes"]) for k in ("support","query")}
        for r in t["source_record_locators"]:
            domain=t["id"].split("-")[1]
            tid=int(t["id"].rsplit("-",1)[1])
            name=files[r["source_file_sha256"]]
            locations[name][r["archive_index"]]=(t["id"],tid,next(cursors[r["role"]]))
    checks=defaultdict(list)
    for name,indexes in locations.items():
        raw=(cache/name).read_bytes()
        assert sha(raw)==structure["input_hashes"]["official_archives"][name]
        for ix,rec,_ in allowed_records(raw,{tid for _,tid,_ in indexes.values()}):
            if ix not in indexes: continue
            task,tid,expected=indexes[ix];assert rec["task_id"]==tid
            rec["traj"]=visible_messages(rec)
            signature,flags=trace_checks(rec)
            assert signature==expected
            checks[task].append(flags)
    result=[]
    for t in tasks:
        rows=checks[t["id"]]
        assert len(rows)==6
        result.append(dict(rank=t["rank"],id=t["id"],checks={k:all(r[k] for r in rows) for k in rows[0]}))
    seal(BASE/"call_linkage_diagnostic.json",encode({"primary_sha256":hfile(BASE/"structure.json"),"freeze_sha256":hfile(BASE/"linkage_protocol_freeze_v2.json"),"rows":result}))
    print("Supplemental structure check sealed; no formal contents emitted.")


if __name__=="__main__":
    from pathlib import Path
    p=argparse.ArgumentParser(); p.add_argument("cache",type=Path)
    args=p.parse_args()
    try:
        main(args.cache)
    except BaseException as e:
        raise SystemExit("Supplemental audit halted without emitting source details: "+type(e).__name__)
