"""Posthoc matched cases and outcome mixture in each support pool, separated by domain."""
from collections import defaultdict
from itertools import product
from math import comb
from blind_inputs import ROOT,RUNS,export_csv,csvrows,check
from selection import ci


def rate(name,rows):
    def both(results):
        return int({'pass','fail'}<=set(results))
    a=[];b=[];all9=[]
    for t,records in rows.items():
        check(len(records)==9,t)
        for key,values in [('multi',a),('repeats',b)]:
            outcome=[r['result'] for r in records if r[key]]
            check(len(outcome)==5,t)
            values.append(both(outcome))
        all9.append(both([r['result'] for r in records]))
    changes=[x-y for x,y in zip(a,b)]
    delta,lo,hi=ci(changes)
    m=changes.count(1)
    s=changes.count(-1)
    d=m+s
    p=min(1.0,2*sum(comb(d,i) for i in range(min(m,s)+1))/2**d)
    return dict(scope=name,n=len(a),all9=sum(all9),multi=sum(a),repeats=sum(b),multi_only=m,
                repeats_only=s,delta_pp=delta,low_pp=lo,high_pp=hi,exact_p=round(p,9))


def tau():
    records=defaultdict(list)
    for r in csvrows(ROOT/'tau_outcomes.csv'):
        if r['main']=='1' and r['role']=='support':
            complete=r['normal_end']=='1' and r['transfer']=='0'
            strict=complete and r['artifact_match']=='1' and r['receipt_opaque']=='0' and r['reply_hidden']=='0'
            records[r['task_id']].append(dict(multi=r['repeat']=='1',repeats=r['alias']=='q35_35b',
                                             result=r['outcome'],complete=complete,strict=strict))
    yield rate('tau_main',records)
    for f in ('complete','strict'):
        yield rate('tau_'+f,{t:[dict(r,result=r['result'] if r[f] else 'excluded') for r in rr]
                             for t,rr in records.items()})


def web():
    by_task=defaultdict(list)
    for r in csvrows(RUNS/'index.csv'):
        if r['domain']=='web' and r['role']=='support':
            by_task[r['task_id']].append(r)
    records=defaultdict(list)
    for r in csvrows(ROOT/'web/samples.csv'):
        if r['role']!='support':
            continue
        task=r['task_id']
        job=by_task[task][int(r['sample'][1:])-1]
        multi=job['repeat']=='1'
        reps=job['alias']=='q35_35b'
        check(multi==(r['multi']=='1') and reps==(r['repeats']=='1') and job['status']==r['status'],task)
        records[task].append(dict(id=job['id'],multi=multi,repeats=reps,alias=job['alias'],
                                  turns=int(job['turns']),result=r['result'],strict=r['strict']=='1'))
    matches=[]
    for t,rr in records.items():
        pairs=list(product([r for r in rr if r['result']=='pass'],[r for r in rr if r['result']=='fail']))
        if not pairs:
            continue
        p,n=min(pairs,key=lambda ab:(ab[0]['alias']!=ab[1]['alias'],abs(ab[0]['turns']-ab[1]['turns']),
                                     ab[0]['id'],ab[1]['id']))
        matches.append(dict(task_id=t,pass_job=p['id'],fail_job=n['id'],strict=int(p['strict']),
                            same_model=int(p['alias']==n['alias'])))
    check(len(matches)==80,'web')
    export_csv('web_pairs.csv',matches)
    yield rate('web_paired',records)
    yield rate('web_strict',{t:rr for t,rr in records.items() if rr[0]['strict']})


if __name__=='__main__':
    export_csv('panel_coverage.csv',[*tau(),*web()])
