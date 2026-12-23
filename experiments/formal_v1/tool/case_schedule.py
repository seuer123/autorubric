"""Prepare method-blind source review for every binary disagreement plus fixed controls."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'scale_v1'))
from study_io import key, load, save, sha

def prepare():
    base=HERE/'case_review'
    prereg=load(base/'plan.lock.json')
    if prereg['schedule_code']!=sha(__file__):raise ValueError('Audit sampler differs')
    forecast=HERE/'study/predictions.json'
    receipt=load(HERE/'study/predictions.lock.json')
    if sha(forecast)!=receipt['files'][str(forecast.relative_to(HERE.parents[2]))]:raise ValueError('Forecast lock differs')
    roles=load(HERE/'materials/role_index.json')['tasks']
    records={(r['task'],r['query'],r['endpoint'],r['arm']):r['state'] for r in load(forecast)['rows']}
    pending=[]
    for t in roles:
        for q in t['reference']:
            for ep in ('C','R'):
                k=(t['task_alias'],q['blind_query_alias'],ep)
                a,b=[records[(*k,arm)] for arm in ('coverage','route_evidence')]
                flag=(a=='violated')!=(b=='violated')
                pending.append((key(['blind-witness-sampling',*k]),k,q,flag))
    pending.sort()
    controls={ep:{k for _,k,_,flag in pending if not flag and k[2]==ep} for ep in ('C','R')}
    selected_controls=set()
    for ep,available in controls.items():
        selected_controls.update([k for _,k,_,_ in pending if k in available][:2])
    binding=[];candidate_inputs=[]
    for h,k,q,flag in pending:
        if not flag and k not in selected_controls:continue
        raw_path=HERE/'materials'/q['path']
        if sha(raw_path)!=q['sha256']:raise ValueError('Source differs')
        raw=load(raw_path)
        mat={'endpoint':k[2],'question':raw['endpoints'][k[2]],'policy':raw['policy'],'events':raw['query']['events']}
        audit_id=h[:15]
        p=base/'inputs'/(audit_id+'.json')
        save(p,mat)
        binding.append({'blind_id':audit_id,'task':k[0],'query':k[1],'endpoint':k[2],'reason':'disagreement' if flag else 'control'})
        candidate_inputs.append({'id':audit_id,'sha256':sha(p)})
    save(base/'blind_manifest.json',{'cases':candidate_inputs,'protocol':sha(base/'plan.lock.json')})
    save(base/'crosswalk.json',{'predictions':sha(forecast),'cases':binding})
    print('Prepared',len(binding),'blinded source cases')

if __name__=='__main__':prepare()
