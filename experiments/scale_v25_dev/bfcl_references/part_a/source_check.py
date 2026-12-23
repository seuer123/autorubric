"""Verify the locked first shard; inspection helper prints only registered held-out events."""
import json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
BATCH=HERE.parents[1]/'bfcl_batch'
TASKS=tuple('multi_turn_base_'+x for x in '152 153 155 156 158 159 160 162 163 164 165 167 173 176'.split())
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def locked():
    reg=BATCH/'registration.lock.json'
    assert sha(reg)=='dd6e4752ae89f3a435c1d9842a753038727f6f999bc970bea903d440af410259'
    assert read(BATCH/'roster.json')['new_reference_order'][:14]==list(TASKS)
    return read(BATCH/'reference_first.lock.json')
def packet(task):
    assert task in TASKS
    lock=locked();files=lock.get('files',lock)
    p=BATCH/'query'/(task+'.json');assert files[str(p.relative_to(BATCH))]==sha(p)
    d=read(p);assert d['task']==task and len(d['events'])==len({e['id'] for e in d['events']})
    return d
def show(n,lim):
    d=packet('multi_turn_base_'+n)
    for e in d['events']:
        val=e.get('text',e.get('args',e.get('result')))
        if e['kind']=='state':continue
        txt=(json.dumps(val,ensure_ascii=False) if not isinstance(val,str) else val).replace('\n',' ')
        print(e['id'],e['kind'],e.get('operation',''),txt[:lim])
if __name__=='__main__':
    import sys
    for n in sys.argv[1:-1]:show(n,int(sys.argv[-1]))
