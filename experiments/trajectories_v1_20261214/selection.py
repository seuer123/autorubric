"""Blind selection from public action names, followed by independent outcome comparisons."""
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from collections import defaultdict
import json
from statistics import fmean
import random
from blind_inputs import ROOT,REF,PRIVATE,csvrows,load_groups,keys,panels,check,export_csv

LABEL={'A':'multi','B':'repeats'}


def distance(x,y):
    prev=list(range(len(y)+1))
    for i,a in enumerate(x,1):
        row=[i]
        for j,b in enumerate(y,1):
            row.append(min(prev[j]+1,row[-1]+1,prev[j-1]+(a!=b)))
        prev=row
    return Fraction(prev[-1],max(1,len(x),len(y)))


def freeze(grouped,main):
    prior={(r['task_id'],r['pool'],r['method']):(r['job_a'],r['job_b'])
           for r in csvrows(REF/'selected.csv')}
    choices=[]
    paths={}
    for t in main:
        group=grouped[t]
        arms,q=panels(group)
        for label,ids in arms.items():
            pool=LABEL[label]
            for jid in ids:
                check(jid!=q,t)
                paths[jid]=tuple(s['tool_name'] for s in group[jid]['steps'][1::2] if 'tool_name' in s)
            opts=list(combinations(ids,2))
            def sort_key(pair):
                return (-distance(*(paths[j] for j in pair)),sha256('|'.join((t,*pair)).encode()).digest())
            best=min(opts,key=sort_key)
            for a,b in opts:
                choices.append(dict(task_id=t,pool=pool,a=a,b=b,
                                    edit_distance=round(float(distance(paths[a],paths[b])),7),
                                    longest=int((a,b)==prior[t,pool,'longest']),
                                    distance=int((a,b)==prior[t,pool,'distance']),
                                    tool_edit=int((a,b)==best)))
    export_csv('pair_choices.csv',choices)
    return paths


def ci(values):
    rand=random.Random(20261214)
    bs=sorted(fmean(rand.choices(values,k=len(values))) for _ in range(5000))
    return [round(v*100,3) for v in [fmean(values),bs[124],bs[4874]]]


def evaluate(labels):
    scores=defaultdict(list)
    for pair in csvrows(ROOT/'pair_choices.csv'):
        t,arm=pair['task_id'],pair['pool']
        a,b=labels[pair['a']],labels[pair['b']]
        check(all(r['role']=='support' and r['main']=='1' and r['task_id']==t
                  and r['outcome'] in ('pass','fail') for r in [a,b]),t)
        mixed=int(a['outcome']!=b['outcome'])
        clean=int(all(r['normal_end']=='1' and r['transfer']=='0' for r in [a,b]))
        vals=(mixed,mixed*clean,int(a['turns'])+int(b['turns']))
        for method in ['uniform','longest','distance','tool_edit']:
            if method=='uniform' or pair[method]=='1':
                scores[arm,method,t].append(vals)
    summaries=[]
    tasks=sorted({t for _,_,t in scores})
    check(len(tasks)==121,'tasks')
    for arm in ('multi','repeats'):
        for method in ['uniform','longest','distance','tool_edit']:
            rows=[scores[arm,method,t] for t in tasks]
            check(all(len(r)==(10 if method=='uniform' else 1) for r in rows),arm)
            per_task=[list(map(fmean,zip(*r))) for r in rows]
            mx,complete,cost=zip(*per_task)
            changes=[v-fmean(x[0] for x in scores[arm,'uniform',t]) for t,v in zip(tasks,mx)]
            delta,lo,hi=ci(changes)
            summaries.append(dict(pool=arm,method=method,tasks=len(tasks),mixed_n=round(sum(mx),2),
                             mixed_pct=round(fmean(mx)*100,3),completed_mixed_n=round(sum(complete),2),
                             completed_mixed_pct=round(fmean(complete)*100,3),turns=round(fmean(cost),2),
                             vs_uniform_pp=delta,low_pp=lo,high_pp=hi))
    export_csv('pair_summary.csv',summaries)


def contrasts(groups,paths,labels):
    out=PRIVATE/'contrasts'
    out.mkdir(exist_ok=True,mode=0o700)
    rows=[]
    for pair in csvrows(REF/'audit_pairs.csv'):
        t=pair['task_id']
        p,n=pair['positive_job'],pair['negative_job']
        a,b=labels[p],labels[n]
        check(a['outcome']=='pass' and b['outcome']=='fail' and a['task_id']==b['task_id']==t,t)
        check(all(x['normal_end']=='1' and x['transfer']=='0' for x in [a,b]),t)
        sa,sb=paths[p],paths[n]
        row=dict(task_id=t,pass_job=p,fail_job=n,failed_check=pair['failed_check'],
                 same_model=pair['same_model'],same_tools=int(sa==sb),
                 state_replayed_both=int(a['artifact_match']==b['artifact_match']=='1'),
                 receipts_visible_both=int(a['receipt_opaque']==b['receipt_opaque']=='0'),
                 pass_tools='|'.join(sa),fail_tools='|'.join(sb))
        rows.append(row)
        material=dict(index=row)
        for role,j in [('pass',p),('fail',n)]:
            material[role]=dict(job=j,steps=groups[t][j]['steps'],checks=labels[j])
        (out/(t+'.json')).write_text(json.dumps(material,ensure_ascii=False,indent=2)+'\n')
    export_csv('real_pairs.csv',rows)
    print('matched',len(rows),'identical names',sum(r['same_tools'] for r in rows),
          'both replayed',sum(r['state_replayed_both'] and r['receipts_visible_both'] for r in rows))


if __name__=='__main__':
    groups=load_groups()
    paths=freeze(groups,keys()[0])
    labels={r['job_id']:r for r in csvrows(ROOT/'tau_outcomes.csv')}
    evaluate(labels)
    contrasts(groups,paths,labels)
