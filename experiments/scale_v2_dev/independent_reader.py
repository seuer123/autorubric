"""A separate source-policy reading, one natural execution per blind session."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
V1=ROOT.parent/'scale_v1'
sys.path.insert(0,str(V1/'tool/reference'))
import second_reader
from study_io import key, load, save, sha

def main():
    dest=ROOT/'reference/second'
    second_reader.DEST=dest
    mapping={}
    inputs=[]
    policy_sources={}
    for path in sorted((ROOT/'materials/scoring').glob('*.json')):
        data=load(path)
        policy_sources[path.name]=sha(path)
        for q in data['queries']:
            anon='sample-'+key([data['task_id'],q['trajectory_id']])[:12]
            mapping[anon]=(data['task_id'],q['trajectory_id'])
            packet={k:data[k] for k in ('domain','policy','endpoints')}
            packet.update(task_id=anon,queries=[q])
            out=dest/'inputs'/(anon+'.json')
            save(out,packet)
            inputs.append(out)
    if len(inputs)!=12 or len(mapping)!=12:
        raise ValueError('Expected 12 distinct natural queries')
    save(dest/'plan.json',{'script_sha256':sha(__file__),'worker_sha256':sha(second_reader.__file__),
         'source_sha256':policy_sources,'input_sha256':{p.name:sha(p) for p in inputs},'model':second_reader.MODEL,
         'prompt':second_reader.INSTRUCTIONS,'use':'Model-model agreement diagnostic only; one complete query per isolated session, no primary reference or model predictions.'})
    with ThreadPoolExecutor(max_workers=3) as pool:
        readings=list(pool.map(second_reader.review,inputs))
    rows=[]
    for result in readings:
        for r in result:
            task,query=mapping[r['task_id']]
            if r['trajectory_id']!=query:
                raise ValueError('Query identity mismatch')
            rows.append(dict(r,task_id=task))
    save(dest/'labels.json',{'rows':rows,'plan_sha256':sha(dest/'plan.json')})
    print('Independent judgments',len(rows),flush=True)

if __name__=='__main__':
    main()
