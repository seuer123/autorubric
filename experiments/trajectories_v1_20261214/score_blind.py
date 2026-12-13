"""Score the frozen new-run pilot. Recompute saved judgments without calling a model."""
from hashlib import sha256
from math import comb
from collections import Counter
from itertools import combinations
import json
from blind_inputs import ROOT, BLIND, check, keys, csvrows, export_csv
from selection import ci

ARMS=['direct','A','B']


def read(name):
    return json.loads((ROOT/name).read_bytes())


def get_scores():
    for name,expected in {
            'rules_A.json':'c903fa95a25d0376da55eb8a45934554e7559914c263f8030386c5657ef55770',
            'rules_B.json':'d4fc3bb106d329df318626a6f388ce4c072f781b9c74cb329ed2f92e7765c7dd',
            'blind_index.csv':'e2f64047364b09f25c827520f1d9a14a59c34456ee73be2e736f5020330f6536',
            'design.md':'fc9fb3d0f488c4d1c6f06579bc017fa6f156e66c2d771c564547775d67c4b5c0'
    }.items():
        check(sha256((ROOT/name).read_bytes()).hexdigest()==expected,name)
    main,subset=keys()
    refs={r['job_id']:r for r in csvrows(ROOT/'tau_outcomes.csv')}
    pilot=[r for r in csvrows(ROOT/'blind_index.csv') if r['first']=='1']
    ids={p['topic'] for p in pilot}
    check(len(pilot)==len(ids)==16 and set(p['task_id'] for p in pilot)==set(subset),'pilot')
    pred={arm:read('votes_'+arm+'.json') for arm in ARMS}
    for arm in ARMS:
        check(set(pred[arm])==ids,arm)
        if arm!='direct':
            rules=read('rules_'+arm+'.json')
            check(set(rules)==ids and all(isinstance(v,list) and 3<=len(v)<=5
                  and all(isinstance(s,str) and s for s in v) for v in rules.values()),'rules')
    output=[]
    for p in pilot:
        t,topic,q=p['task_id'],p['topic'],p['query_id']
        ref=refs[q]
        check(ref['task_id']==t and ref['main']=='1' and ref['role']=='query' and
              ref['outcome'] in ('pass','fail'),q)
        for group in ('A','B','query'):
            if BLIND.exists():
                path=BLIND/'first'/group/(topic+'.txt')
                check(sha256(path.read_bytes()).hexdigest()==p[group+'_hash'],topic)
            if group!='query':
                jobs=p[group+'_jobs'].split('|')
                check(len(set(jobs))==5 and all(k!=q and refs[k]['role']=='support'
                      and refs[k]['task_id']==t for k in jobs),q)
        strict=int(ref['artifact_match']=='1' and all(ref[k]=='0' for k in
                   ['receipt_opaque','receipt_mismatch','reply_hidden']))
        row=dict(task_id=t,topic=topic,query=q,strict=strict,target=int(ref['outcome']=='pass'))
        for arm in ARMS:
            v=pred[arm][topic]
            check(type(v['passed']) is bool and type(v['uncertain']) is bool and v['evidence'].strip(),topic)
            row[arm]=int(v['passed'])
            row[arm+'_uncertain']=int(v['uncertain'])
        output.append(row)
    return output


def summarize(rows):
    summary,diff=[],[]
    for subset in ('pilot','strict'):
        group=[r for r in rows if subset=='pilot' or r['strict']]
        n=len(group)
        for arm in ARMS:
            tp,tn,fp,fn=[sum(r[arm]==a and r['target']==b for r in group)
                          for a,b in [(1,1),(0,0),(1,0),(0,1)]]
            summary.append(dict(subset=subset,arm=arm,n=n,correct=tp+tn,accuracy_pct=round((tp+tn)*100/n,2),
                     tp=tp,tn=tn,fp=fp,fn=fn,uncertain=sum(r[arm+'_uncertain'] for r in group)))
        for a,b in [('A','direct'),('B','direct'),('A','B')]:
            changes=[int(r[a]==r['target'])-int(r[b]==r['target']) for r in group]
            better,worse=changes.count(1),changes.count(-1)
            d=better+worse
            p=min(1.,2*sum(comb(d,j) for j in range(min(better,worse)+1))/2**d)
            delta,lo,hi=ci(changes)
            diff.append(dict(subset=subset,a=a,b=b,n=n,better=better,worse=worse,tied=n-d,
                             delta_pp=delta,low_pp=lo,high_pp=hi,exact_p=round(p,6)))
    return summary,diff


if __name__=='__main__':
    rows=get_scores()
    summary,diff=summarize(rows)
    export_csv('pilot_cases.csv',rows)
    export_csv('pilot_summary.csv',summary)
    export_csv('pilot_differences.csv',diff)
    print(summary[:3])
