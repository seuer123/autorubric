"""Replay only the four registered part2 environment Queries. Does not run any action."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import duckdb

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EXP = ROOT.parents[1]
sys.path.insert(0, str(EXP / 'scale_v16_dev/oro_study'))
from materials import collect, data_file

def sha(data):
    return hashlib.sha256(data).hexdigest()

def public_fields(value):
    if isinstance(value, dict):
        return {k: public_fields(v) for k,v in value.items()
                if k not in {'reason', 'reasoning', 'justification'}}
    if isinstance(value, list):
        return [public_fields(v) for v in value]
    return value

def get_queries():
    registry = json.loads((ROOT/'registration.lock.json').read_bytes())
    assert sha((ROOT/'registration.lock.json').read_bytes()).startswith('72180e')
    for name, expected in registry['files'].items():
        assert sha((ROOT/name).read_bytes()) == expected
    roster = json.loads((ROOT/'roster.json').read_bytes())
    chosen = roster['reference_shards']['part2']
    assert chosen == ['TF8-composed-500287','TF8-composed-500291','TF8-composed-503444','TF8-composed-500623']
    asset = data_file()
    with duckdb.connect() as db:
        for task in chosen:
            q = next(t['held_out_query'] for t in roster['tasks'] if t['task']==task)
            rows=db.execute("""
                SELECT list_transform(steps,s->struct_pack(step_id:=s.step_id, source:=s.source,
                       message:=case when s.source='user' then s.message end,
                       unlinked_speech:=s.source='agent' and length(s.message)>0 and not coalesce(
                         list_contains(list_transform(list_filter(s.tool_calls,c->c.function_name='message'),
                           c->json_extract_string(c.arguments_json,'$.content')), s.message), false),
                       calls:=list_transform(s.tool_calls,c->struct_pack(id:=c.tool_call_id,name:=c.function_name,arguments:=c.arguments_json)),
                       receipts:=list_transform(s.observation_results,o->struct_pack(id:=o.source_call_id,body:=o.content))))
                FROM read_parquet(?) WHERE track='environment' AND task_id=? AND episode_result_id=?
                     AND agent_id=? AND agent_version_id=? AND eval_run_id=?
                """,[str(asset),task,q['episode'],q['agent'],q['agent_version'],q['run_id']]).fetchall()
            assert len(rows)==1
            assert not any(s['unlinked_speech'] for s in rows[0][0])
            ev, _ = collect(rows[0][0])
            ev = [(a,role,public_fields(body)) for a,role,body in ev]
            for a,role,body in ev:
                if role=='assistant' and body['tool']=='message':
                    receipts=[v for _,r,v in ev if r=='tool' and v['for']==a]
                    assert len(receipts)==1 and receipts[0]['result']['sent'] is True
            yield task,q['episode'],ev

def main():
    opts=argparse.ArgumentParser()
    opts.add_argument('--summary',action='store_true')
    opts.add_argument('--task')
    opts.add_argument('--events',nargs='*')
    args=opts.parse_args()
    ref = None if args.summary or args.events else json.loads((HERE/'part2.json').read_bytes())
    for task,q,events in get_queries():
        if args.task and not task.endswith(args.task):
            continue
        if ref:
            rows=[r for r in ref['rows'] if (r['task'],r['query'])==(task,q)]
            assert sorted(r['endpoint'] for r in rows)==['budget','hard_order_terms','reports','stock']
            ids={a for a,_,_ in events}
            assert all(set(r['witness_events'])<=ids for r in rows)
            print(task,len(rows),'event witnesses located')
            continue
        print(task,q)
        for a,role,body in events:
            if args.events and a not in args.events:
                continue
            if role=='user':
                print(a,'user',body)
                continue
            tool=body['tool']
            payload=body.get('result',body.get('arguments'))
            if role=='assistant' and isinstance(payload,dict):
                payload={k:v for k,v in payload.items() if k not in {'reason','reasoning','justification'}}
            if args.events or tool in {'message','send_message','place_test_order','inspect_stock','add_to_cart','request_clarification','message_user','ask_user','respond_to_user'}:
                print(a,role,tool,json.dumps(payload,ensure_ascii=False))
            elif role=='tool':
                print(a,tool, list(payload) if isinstance(payload,dict) else type(payload).__name__)
if __name__=='__main__':
    main()
