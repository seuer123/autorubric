"""Replay the old generic auditor verbatim on the new single-query envelopes."""
from collections import Counter
import sys,json
from material import HERE,OLD,ROWS,material,sha,load
sys.path.insert(0,str(OLD))
from audit import inspect,dump

def rewrite(s):
    if isinstance(s,dict):return {k:rewrite(v) for k,v in s.items()}
    if isinstance(s,list):return [rewrite(v) for v in s]
    if isinstance(s,str) and s.startswith('/queries/0/events/'):return '/query/events/'+s[len('/queries/0/events/'):]
    return s

def replay():
    plan=load(HERE/'plan.json')
    assert sha(HERE/'plan.json')==load(HERE/'plan.lock.json')['sha256']
    for f,h in plan['old_method'].items():assert sha(OLD/f)==h
    result=[]
    for n in range(1,25):
        spec,d=material(n)
        domain={'# Retail agent policy':'retail','# Airline Agent Policy':'airline'}[d['policy'][0]['text']]
        inspected=rewrite(inspect(d['query'],domain,0))
        inspected.update(query_id=spec['query'],task=spec['task'],query_index=spec['ordinal'],source=spec['path'],source_sha256=spec['sha256'])
        rules={p for w in inspected['write_receipts'] for p in w['rules']} | ({'p007','p009'} if domain=='airline' else {'p011','p013'})
        inspected['policy']=[{'id':p['id'],'text':p['text'],'path':f'/policy/{i}/text'} for i,p in enumerate(d['policy']) if p['id'] in rules]
        result.append(inspected)
    return result
if __name__=='__main__':
    (HERE/'mechanical.json').write_text(dump(replay()))
