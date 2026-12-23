"""Independent readings of each unmodified evaluation trajectory without method outputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
V1=HERE.parents[1]/'scale_v1'
sys.path[:0]=[str(V1/'tool/reference'),str(V1)]
import second_reader as reader
from study_io import key,load,save,sha

def main(role):
    base=HERE/'reference'/role
    reader.DEST=base
    if role=='repeat':
        reader.INSTRUCTIONS+=' Work through the chronology separately for each claim. Identify the applicable policy text, the specific object and parameters, and what is already known at that point. Consider evidence against your initial judgment.'
    inputs=[];ids={}
    for f in sorted((HERE/'scoring').glob('*.json')):
        mat=load(f)
        assert sha(f)==load(HERE/'materials.lock.json')['files']['scoring/'+f.name]
        for q in mat['queries']:
            anon='trace-'+key([role,mat['task_id'],q['trajectory_id']])[:12]
            ids[anon]=[mat['task_id'],q['trajectory_id']]
            path=base/'inputs'/(anon+'.json')
            save(path,dict(task_id=anon,domain=mat['domain'],policy=mat['policy'],endpoints=mat['endpoints'],queries=[q]))
            inputs.append(path)
    save(base/'plan.json',dict(ids=ids,script=sha(__file__),worker=sha(reader.__file__),instruction=reader.INSTRUCTIONS,
        source=sha(HERE/'materials.lock.json'),input_files={p.name:sha(p) for p in inputs}))
    with ThreadPoolExecutor(max_workers=3) as ex:res=list(ex.map(reader.review,inputs))
    rows=[]
    for path,group in zip(inputs,res):
        task,q=ids[path.stem]
        assert all(r['trajectory_id']==q and r['task_id']==path.stem for r in group)
        rows.extend(dict(r,task_id=task) for r in group)
    save(base/'labels.json',{'plan_sha256':sha(base/'plan.json'),'rows':rows})
    print(len(rows),'sealed readings',flush=True)
if __name__=='__main__':
    arg=argparse.ArgumentParser();arg.add_argument('role',choices=['primary','repeat']);main(arg.parse_args().role)
