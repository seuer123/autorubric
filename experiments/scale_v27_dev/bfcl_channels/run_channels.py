from pathlib import Path
from collections import Counter
import json
import sys
from time import process_time_ns
from channels import extract,rank_pair
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1];V26=EXP/'scale_v26_dev';AUDIT=V26/'bfcl_selection_audit'
sys.path.insert(0,str(AUDIT))
from selection import read,save,digest,all_data,rank
def register():
    local=['run_channels.py','channels.py','test_channels.py','protocol.json']
    deps=[AUDIT/'selection.py',V26/'bfcl_pool/material.lock.json',V26/'bfcl_projection/material.lock.json',V26/'bfcl_projection/privacy_addendum/results.json',EXP/'scale_v25_dev/bfcl_batch/v2/material.lock.json',EXP/'scale_v25_dev/bfcl_study/select_support.py',EXP/'scale_v25_dev/bfcl_study/protocol.json',V26/'bfcl_pool/admission.json']
    save(HERE/'registration.lock.json',{'files':{s:digest(HERE/s) for s in local},'sources':{a.relative_to(EXP).as_posix():digest(a) for a in deps},'timing':'After synthetic tests, before applying this selector to any natural episode.'})
def registered():
    obj=read(HERE/'registration.lock.json')
    assert all(digest(HERE/x)==h for x,h in obj['files'].items())
    assert all(digest(EXP/x)==h for x,h in obj['sources'].items())
def application():
    registered();selections={};details={};cost={}
    for task,tracks in all_data():
        start=process_time_ns();candidates,baseline=rank(task,tracks);by={s:extract(t) for s,t in tracks.items()};st=process_time_ns()
        choices=[];proofs={}
        for old in candidates:
            pair=old['pair'];sc,p,miss=rank_pair(pair,by)
            choices.append({'pair':pair,'score':sc,'coverage':old['coverage'],'tie':old['tie'],'best_singleton_gap_by_slot':miss})
            proofs[tuple(pair)]=p
        cv=baseline['coverage']['pair'];bc=next(x for x in choices if x['pair']==cv)
        best=max(choices,key=lambda x:(x['score'],x['coverage'],x['tie']))
        strict=best['score']>bc['score']
        assert (best['pair']!=cv)==strict
        evidence=best['pair']
        selections[task]={'random':baseline['random']['pair'],'coverage':cv,'evidence':evidence,'pool_count':len(tracks),
              'eligible_pairs':len(choices),'coverage_score':bc['score'],'evidence_score':best['score'],'strict_improvement':strict,
              'witnesses':proofs[tuple(evidence)],'per_singleton_gap':best['best_singleton_gap_by_slot']}
        details[task]=choices;cost[task]={'baseline_and_features_ns':st-start,'channel_rank_cpu_ns':process_time_ns()-st}
    return selections,details,cost
def main():
    cmd=sys.argv[1]
    if cmd=='register':register();return
    assert cmd in ('apply','verify')
    sel,rows,cost=application()
    assert len(sel)==28 and sum(v['eligible_pairs'] for v in sel.values())==384
    if cmd=='apply':
        save(HERE/'selection.json',sel);save(HERE/'pair_audit.json',rows)
        if not (HERE/'costs.json').exists():save(HERE/'costs.json',{'tasks':cost,'model_calls':0})
        save(HERE/'selection.lock.json',{'files':{k:digest(HERE/k) for k in ('registration.lock.json','selection.json','pair_audit.json','costs.json')}})
    lock=read(HERE/'selection.lock.json')
    assert all(digest(HERE/k)==h for k,h in lock['files'].items())
    assert read(HERE/'selection.json')==json.loads(json.dumps(sel)) and read(HERE/'pair_audit.json')==rows
    print('verified',len(sel),'tasks,',sum(v['strict_improvement'] for v in sel.values()),'strictly different from coverage',flush=True)
if __name__=='__main__':main()
