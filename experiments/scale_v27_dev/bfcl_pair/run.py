"""Freeze selector and sources before a single application to all previously admitted tasks."""
from itertools import combinations
import hashlib
import json
from pathlib import Path
import sys
from time import process_time_ns,perf_counter_ns
from collections import Counter
from rule import compare,observe
HERE=Path(__file__).resolve().parent
PREV=HERE.parents[1]/'scale_v26_dev'
EXP=HERE.parents[1]
AUD=PREV/'bfcl_selection_audit'
sys.path.insert(0,str(AUD))
from selection import all_data,rank,read,digest,save
def register():
    files=['rule.py','run.py','test_rule.py','protocol.json']
    deps=[AUD/'selection.py',PREV/'bfcl_pool/material.lock.json',PREV/'bfcl_projection/material.lock.json',PREV/'bfcl_projection/privacy_addendum/results.json',EXP/'scale_v25_dev/bfcl_batch/v2/material.lock.json',EXP/'scale_v25_dev/bfcl_study/select_support.py',EXP/'scale_v25_dev/bfcl_study/protocol.json',PREV/'bfcl_pool/admission.json']
    save(HERE/'registration.lock.json',{'files':{n:digest(HERE/n) for n in files},'dependencies':{p.relative_to(EXP).as_posix():digest(p) for p in deps},'status':'frozen_after_synthetic_tests_before_applying_this_rule_to_real_Support'})
def confirm():
    r=read(HERE/'registration.lock.json')
    assert all(digest(HERE/n)==h for n,h in r['files'].items())
    assert all(digest(EXP/n)==h for n,h in r['dependencies'].items())
def execute():
    confirm()
    if (HERE/'selection.lock.json').exists():
        verify()
        return
    out={};detail={};cost={};start=perf_counter_ns()
    for task,pool in all_data():
        clock=process_time_ns();base,old=rank(task,pool)
        cov=old['coverage']['pair'];obs={s:observe(e) for s,e in pool.items()};time1=process_time_ns()
        entries=[]
        for prior in base:
            pair=prior['pair'];score,anchors,exclude=compare(pair,obs)
            entries.append({'pair':pair,'native_evidence_score':list(score),'coverage_tuple':prior['coverage'],'tie':prior['tie'],'anchors':anchors,'suppressed':exclude})
        winner=max(entries,key=lambda z:(z['native_evidence_score'],z['coverage_tuple'],z['tie']))
        base=next(x for x in entries if x['pair']==cov)
        better=winner['native_evidence_score']>base['native_evidence_score']
        assert (winner['pair']!=cov)==better
        e=winner['pair']; money=[p for scope in winner['anchors'].values() for p in scope if p['facts'][0]['evidence']=='amount']
        out[task]={'random':old['random']['pair'],'coverage':cov,'evidence':e,'previous_evidence':old['evidence']['pair'],
                   'coverage_evidence_score':base['native_evidence_score'],'evidence_score':winner['native_evidence_score'],
                   'changed_vs_coverage':better,'changed_vs_previous_evidence':e!=old['evidence']['pair'],'fallback_or_tie':not better,
                   'pool_count':len(pool),'eligible_pairs':len(entries),'selected_anchors':winner['anchors'],'money_witnesses':len(money)}
        detail[task]=entries
        end=process_time_ns();cost[task]={'baseline_and_feature_cpu_ns':time1-clock,'new_evidence_cpu_ns':end-time1}
    assert len(out)==28 and sum(x['eligible_pairs'] for x in out.values())==384
    save(HERE/'selection.json',out);save(HERE/'pair_audit.json',detail)
    save(HERE/'costs.json',{'per_task':cost,'elapsed_ns_read_verify_select_and_write':perf_counter_ns()-start,'model_calls':0,'queried_evaluation_episodes':0})
    save(HERE/'selection.lock.json',{'files':{n:digest(HERE/n) for n in ('registration.lock.json','selection.json','pair_audit.json','costs.json')}})
    verify()
def verify():
    confirm()
    lock=read(HERE/'selection.lock.json')
    assert all(digest(HERE/n)==v for n,v in lock['files'].items())
    meta=read(HERE/'selection.json');details=read(HERE/'pair_audit.json')
    for t,tracks in all_data():
        row=meta[t];candidates,old=rank(t,tracks);obs={s:observe(events) for s,events in tracks.items()}
        assert len(candidates)==row['eligible_pairs'] and old['coverage']['pair']==row['coverage'] and old['random']['pair']==row['random']
        for raw,saved in zip(candidates,details[t]):
            sc,anchors,supp=compare(raw['pair'],obs)
            assert saved['native_evidence_score']==list(sc) and saved['suppressed']==supp
            assert saved['anchors']==json.loads(json.dumps(anchors))
        assert row['evidence']==max(details[t],key=lambda x:(x['native_evidence_score'],x['coverage_tuple'],x['tie']))['pair']
        if row['changed_vs_coverage']:assert row['evidence_score']>row['coverage_evidence_score']
    print('verified 28 tasks, 384 exhaustively scored pairs, preserved coverage and random,',sum(v['changed_vs_coverage'] for v in meta.values()),'strict changes')
if __name__=='__main__':{'register':register,'apply':execute,'verify':verify}[sys.argv[1]]()
