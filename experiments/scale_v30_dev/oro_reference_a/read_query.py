"""Restrict reads to signed part1 files; print sparse indices for independent human review."""
import json,sys
from prepare import HERE,sha,load
from role_bind import INTAKE, IDS, bound
LOCK=INTAKE/"reference_parts/part1.lock.json"
def get(task):
    assert task in IDS
    binding=load(HERE/"query_binding.json")
    assert sha(LOCK)==binding["part_lock_sha256"]
    p=INTAKE/"query_native"/(task+".json")
    assert sha(p)==binding["tasks"][task]["sha256"]
    item=load(p)
    assert item["task"]==task and item["query"]==bound()[task]
    return item
def decoded(ev):
    for eid,role,body in ev:
        if isinstance(body,str) and body.startswith('{'):
            try:body=json.loads(body)
            except ValueError:pass
        yield eid,role,body

def overview(task):
    item=get(task)
    for eid,role,body in decoded(item['events']):
        if not isinstance(body,dict): print(eid,role,str(body)[:2200]);continue
        tool=body.get('tool')
        if "arguments" in body:
            arg=body['arguments']
            if tool in {'search','compare','filter'}:print(eid,tool,'request',str(arg)[:430])
            elif tool=='place_test_order' and isinstance(arg,dict):print(eid,tool,'request',{k:v for k,v in arg.items() if k not in ('justification','rationale')})
            else:print(eid,tool,'request',str(arg)[:1400])
        elif "result" in body:
            v=body['result']
            if tool in {'search','compare','filter'}:
                print(eid,tool,'results',len(v.get('results',v.get('compared',[]))) if isinstance(v,dict) else '?')
            else:print(eid,tool,'receipt',str(v)[:2000])
if __name__=="__main__":
    overview(sys.argv[1])
