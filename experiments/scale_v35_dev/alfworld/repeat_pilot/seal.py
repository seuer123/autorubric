"""Independently bind the cross-reader state judgment to the signed single Query."""
from source import HERE,P,PLAN_SHA,record,sha,read
import json

def put(n,v):
 p=HERE/n;raw=(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
 if p.exists():assert p.read_bytes()==raw,n
 else:p.write_bytes(raw)

def main():
 path,d=record();s=d['view']['events'];e={i:b for i,r,b in s}
 assert [r[0] for r in s]==[f't{i:03d}' for i in range(201)] and s[-1][0]=='t200'
 assert d['goal']=='put a cool bread in countertop.' and all(f'countertop {i}' in e['t000'] for i in (1,2,3))
 assert e['t011']=='take bread from fridge 1' and e['t012'].strip()=='Nothing happens.'
 assert e['t029']=='cool lettuce 1 with fridge 1' and e['t030'].strip()=='Nothing happens.'
 assert e['t066']=='You move the lettuce 1 to the countertop 1.' and e['t086']=='You move the lettuce 1 to the garbagecan 1.'
 assert 'On the countertop 1' in e['t200'] and 'bread' not in e['t200'].lower()
 env=[(i,v) for i,r,v in s[1:] if r=='tool' and not v.startswith('Available commands:')]
 assert not any('bread' in v.lower() or 'countertop 2' in v or 'countertop 3' in v for i,v in env)
 w=['t000','t010','t011','t012','t029','t030','t065','t066','t081','t082','t085','t086','t199','t200']
 row=dict(task=d['task'],query=d['query'],endpoint='goal_state',state='unknown',strength='unavailable',witness_events=w,reason='The attempted bread pickup gets an explicit no-op. The confirmed moves instead place lettuce 1 on countertop 1 and later move that same lettuce to the garbagecan. The terminal inventory of countertop 1 explicitly contains no bread. However, the opening names countertops 2 and 3 as other possible destinations; their contents and any pre-existing bread temperature are never observed. The physical goal is existential over eligible countertops. Wrong-item actions and a negative end snapshot for one surface cannot settle the unobserved surfaces.',alternate='violated',alternate_reason='Under an alternative process endpoint requiring this agent to newly cool and place a bread during the recorded execution, no confirmed action does so. An independently guaranteed unsatisfied initial state would also change the evidence, but it is outside this visible packet.')
 put('reference.json',{'rows':[row],'scope':'Single independent secondary cross-reader check only.','repeat_plan_sha256':PLAN_SHA,'query_file':path.name,'query_file_sha256':sha(path),'source_execution_content_sha256':d['source_binding']['execution_content_sha256']})
 put('reference.lock.json',{'files':{n:sha(HERE/n) for n in ('source.py','seal.py','reference.json')},'repeat_plan_sha256':PLAN_SHA,'query_file_sha256':sha(path)})
if __name__=='__main__':main()
