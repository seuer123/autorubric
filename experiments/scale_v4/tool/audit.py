"""Offline integrity audit of prompt substitution, retired receipts, task accounting and coverage."""
from collections import Counter
from pathlib import Path
import hashlib
import json
from study import HERE,REPO,OLD,ARM,DIRECT,load,save,sha,key,packed,prev,check_change,plan

def main():
    locks={}
    for n in ('design','generation','evaluation_inputs','predictions'):
        lp=HERE/f'{n}.lock.json';prev.shared.verify(lp);locks[n]=sha(lp)
    inherited=load(HERE/'inherited_receipts.json');historic=OLD/'predictions.lock.json'
    assert sha(historic)==inherited['old_prediction_lock']
    for f,sig in inherited['copied_bytes_sha256'].items():assert sha(OLD/f)==sha(HERE/'inherited'/f)==sig
    idx=load(HERE/'gen_index.json');si=load(HERE/'score_index.json');history=load(OLD/'gen_index.json')
    ac=load(HERE/'costs.json');pred=load(HERE/'predictions.json')['rows'];old_cost=load(OLD/'costs.json')
    assert len(idx)==18 and len(si)==36 and len(pred)==72
    assert len({(r['task'],r['query'],r['endpoint']) for r in pred})==72
    max_size={};failures=[];warnings=Counter()
    for ph in ('gen','score'):
        sizes=[]
        for p in (HERE/f'{ph}_inputs').glob('*.json'):
            src=load(p);assert key(src)==p.stem;pr=load(HERE/'preflight'/ph/p.name)
            txt=src['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in src.items() if k!='instruction'})+'\n</protocol_data>'
            assert pr['status']=='eligible' and pr['prompt_utf8_bytes']==len(txt.encode())<=160000;sizes.append(pr['prompt_utf8_bytes'])
            attempts=list((HERE/'attempts'/ph/p.stem).glob('*.json'))
            assert len(attempts)<=2
            for f in attempts:
                x=load(f)
                if x['status']!='ok':failures.append({'phase':ph,'packet':p.stem,'attempt':f.stem,'error':x.get('error'),'tool_events':x.get('tool_events',[])})
                if x.get('transport_notes'):warnings[ph]+=1
        max_size[ph]=max(sizes) if sizes else None
        old_physical=next(x for x in ac['physical_deduplicated'] if x['side']=='inherited' and x['phase']==ph)
        assert old_physical['usage']==old_cost[ph]['physical_union']['observed_usage_sum']
    for t,g in idx.items():
        old=load(OLD/'gen_inputs'/(history[t][DIRECT]+'.json'));new=load(HERE/'gen_inputs'/(g[ARM]+'.json'))
        check_change(old,new,'instruction');assert 'observation_index' not in new and new['instruction']==prev.wk.GEN+' '+plan['instruction']
    for r in si:
        o,fail=prev.outcome('gen',r['gen_id'])
        if o:
            old=load(OLD/'score_inputs'/(r['old_score_id']+'.json'));new=load(HERE/'score_inputs'/(r['score_id']+'.json'));check_change(old,new,'rubric')
            assert new['instruction']==prev.wk.JUDGE and new['rubric']==o['criteria'] and new['queries'][0]['id']=='current'
    expected={(t,a,ph) for t in idx for a in [*prev.arms,ARM] for ph in ('gen','score')}
    assert {(x['task'],x['arm'],x['phase']) for x in ac['per_task_arm_phase']}==expected
    assert all(x['logical_positions']==(1 if x['phase']=='gen' else 2) for x in ac['per_task_arm_phase'])
    audit={'source':inherited['old_study'],'locks_sha256':locks,'old_reference_results_opened':False,'template_checked_generations':len(idx),'template_checked_score_positions':len(si),'planned_predictions':len(pred),'missing_predictions':sum(r['state'] is None for r in pred),'historical_payloads_verified_byte_exact':len(inherited['copied_bytes_sha256']),'historical_task_arm_phase_cost_groups_plus_new':len(expected),'max_prompt_bytes':max_size,'failed_attempts_new':failures,'new_attempts_with_transport_notes':dict(warnings)}
    save(HERE/'audit.json',audit);print(sha(HERE/'audit.json'),audit['missing_predictions'],audit['max_prompt_bytes'])
if __name__=='__main__':main()
