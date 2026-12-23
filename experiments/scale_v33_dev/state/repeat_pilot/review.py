"""Only the signed two Query files from the cross-reader assignment, no primary categories."""
from pathlib import Path
import json,hashlib,sys
HERE=Path(__file__).resolve().parent
P=HERE.parent
PLAN="bc59cfbdad9c2630541bda460491d82ad7589196890d3d44ee603636d23348a9"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
def files():
    assert sha(P/'repeat_plan.json')==PLAN
    plan=read(P/'repeat_plan.json')
    assert plan['assignments']['pilot']=='b'
    permitted=plan['files']['b'];t=plan['tasks']['b']
    assert t.startswith('38-') and set(permitted)=={f'{t}__{q}.json' for q in ('48-5','51-5')}
    for fname,h in sorted(permitted.items()):
        f=P/'query_b'/fname
        assert sha(f)==h
        data=read(f);assert data['task']==t and data['source_binding']['trial']==5
        yield f,h,data
def redact(o):
    if isinstance(o,dict):
        return {k:redact(v) for k,v in o.items() if k not in ('name','email','passport','phone','address','passengers','user_id','payment_methods')}
    if isinstance(o,list):return [redact(x) for x in o]
    return o
if __name__=='__main__':
    for f,h,d in files():
        if d['query']!=sys.argv[1]:continue
        for i,role,b in d['view']['events']:
            if len(sys.argv)>2 and i not in sys.argv[2:]:continue
            if role=='tool':
                o=json.loads(b);print(i,o['name'],str(redact(o['arguments']))[:220],str(redact(o['result']))[:(1200 if len(sys.argv)>2 else 285)])
            else:print(i,role,b)
