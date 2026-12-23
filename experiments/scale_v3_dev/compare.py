"""Paired post-freeze comparisons for a prospective development cohort and a retrospective replay."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
from statistics import mean

BASE=Path(__file__).resolve().parent
EXP=BASE.parent
V1=EXP/'scale_v1';V2=EXP/'scale_v2_dev'
FRESH=BASE/'fresh';FULL=BASE/'full_evidence'; BANK=V2/'bank_next_dev'
sys.path.insert(0,str(V1))
from study_io import load, save, sha
from paired_analysis import counts, rates, paired_delta

def check_lock(p,root):
    for name,h in load(p)['files'].items():
        f=(root/name).resolve()
        if not f.is_relative_to(root) or sha(f)!=h:raise ValueError('Freeze mismatch '+name)

def evaluate(pred,refs,arms,pairs,scope):
    tasks=sorted({k[0] for k in refs});a_out={};by={}
    for arm in arms:
        grouped=defaultdict(list)
        for key,ref in refs.items(): grouped[key[0]].append((pred[key,arm]['state'],ref))
        nums={t:counts(grouped[t]) for t in tasks}
        by[arm]={t:rates(c) for t,c in nums.items()}
        total=counts([p for cells in grouped.values() for p in cells])
        macro={}
        for k in rates(total):
            vals=[x[k] for x in by[arm].values() if x[k] is not None]
            macro[k]=mean(vals) if vals else None
        a_out[arm]={'counts':total,'task_macro':macro,'by_task':nums}
    contrasts={}
    for a,b in pairs:
        contrasts[a+'_vs_'+b]={title:paired_delta(by[a],by[b],metric,sign,'v3-'+scope+'-'+metric,[delta])
              for title,metric,sign,delta in [('miss_reduction','miss_rate',-1,.05),('extra_false_penalty','false_penalty_rate',1,.02)]}
    return {'tasks':len(tasks),'cells':len(refs),'arms':a_out,'contrasts':contrasts}

def prediction(study,events,arms):
    check_lock(study/'predictions.lock.json',EXP.parent)
    raw=load(study/'predictions.json')['rows']
    pred={((r['task'],r['query'],r['endpoint']),r['arm']):r for r in raw}
    if len(pred)!=len(raw) or set(pred)!={(k,a) for k in events for a in arms}:raise ValueError('Unaligned prediction grid')
    for (k,_),r in pred.items():
        if not set(r['source_event_ids'])<=events[k]:raise ValueError('Invalid evidence')
    return pred

def grid(path):
    ev={};pol={}
    for f in sorted(path.glob('*.json')):
        d=load(f)
        for q in d['queries']:
            for ep in d.get('endpoints',{'R':None}):
                k=(d['task_id'],q['trajectory_id'],ep)
                ev[k]={e['id'] for e in q['events']};pol[k]={p['id'] for p in d.get('policy',[])}
    return ev,pol

def fresh_ref(role,ev,pol):
    base=FRESH/'reference'/role;plan=load(base/'plan.json');summary=load(base/'labels.json')
    if sha(base/'plan.json')!=summary['plan_sha256']:raise ValueError('Reference plan drift')
    rows=[]
    for filename,h in plan['input_files'].items():
        inp=base/'inputs'/filename
        if sha(inp)!=h:raise ValueError('Reference packet drift')
        out=load(base/'outputs'/filename)
        if out['packet_sha256']!=h:raise ValueError('Invalid reading receipt')
        t,q=plan['ids'][inp.stem]
        for r in out['rows']:
            if (r['task_id'],r['trajectory_id'])!=(inp.stem,q):raise ValueError('Wrong reference identity')
            rows.append(dict(r,task_id=t))
    if sorted(rows,key=str)!=sorted(summary['rows'],key=str):raise ValueError('Unbound reading')
    refs={}
    for r in rows:
        k=(r['task_id'],r['trajectory_id'],r['endpoint'])
        if k in refs or not r['event_ids'] or not r['policy_ids'] or not set(r['event_ids'])<=ev[k] or not set(r['policy_ids'])<=pol[k]:raise ValueError('Invalid reference')
        refs[k]=r['state']
    if set(refs)!=set(ev):raise ValueError('Incomplete reference')
    return refs

def fresh():
    check_lock(FRESH/'materials.lock.json',FRESH)
    study=FRESH/'study'
    for name in ('design','generation','evaluation_inputs'):check_lock(study/(name+'.lock.json'),EXP.parent)
    ev,pol=grid(FRESH/'scoring');arms=load(FRESH/'protocol.json')['arms']
    pred=prediction(study,ev,arms)
    first=fresh_ref('primary',ev,pol);second=fresh_ref('repeat',ev,pol)
    both={k:first[k] if first[k]==second[k] else 'unknown' for k in first}
    pairs=[('grounded_ledger','coverage'),('grounded_direct','coverage'),('grounded_ledger','grounded_direct'),('grounded_ledger','random')]
    a={}
    for name,labs in [('primary',first),('repeat',second),('agreement_only',both)]:
        a[name]={tag:evaluate(pred,{k:v for k,v in labs.items() if tag=='all' or k[2]==tag},arms,pairs,name+tag) for tag in ['all','C','R']}
    rows=[{'task':k[0],'query':k[1],'endpoint':k[2],'primary':first[k],'repeat':second[k],
           'methods':{a:dict(state=pred[k,a]['state'],reason=pred[k,a]['reason'],event_ids=pred[k,a]['source_event_ids']) for a in arms}} for k in sorted(first)]
    save(FRESH/'joined.json',rows)
    save(FRESH/'analysis.json',dict(summary=a,reference_agreement={t:sum(first[k]==second[k] for k in first if k[2]==t) for t in ['C','R']},
        bindings={str(p.relative_to(BASE)):sha(p) for p in [study/'predictions.lock.json',FRESH/'joined.json',FRESH/'reference/primary/labels.json',
        FRESH/'reference/repeat/labels.json',BASE/'analysis_plan.json']},formal_test=False))
def bank():
    stored=load(BANK/'study/reference_comparison.json')
    files={'prediction_lock':BANK/'study/predictions.lock.json','reference_1':BANK/'reference/feasibility.json','reference_2':BANK/'reference/second/labels.json'}
    if any(sha(p)!=stored['source_hashes'][k] for k,p in files.items()):raise ValueError('Retrospective reference binding mismatch')
    check_lock(BANK/'materials.lock.json',BANK);check_lock(FULL/'evaluation_inputs.lock.json',EXP.parent)
    first={(r['task'],r['query'],'R'):r['state'] for r in load(files['reference_1'])['rows']}
    second={(r['task_id'],r['trajectory_id'],'R'):r['state'] for r in load(files['reference_2'])['rows']}
    ev={(f.stem,q['trajectory_id'],'R'):{e['id'] for e in q['events']} for f in (BANK/'materials/scoring').glob('*.json') for q in load(f)['queries']}
    if set(ev)!=set(first) or set(ev)!=set(second):raise ValueError('Original bank reference grid changed')
    arms=load(BANK/'study/protocol.json')['arms']
    previous=prediction(BANK/'study',ev,arms);new=prediction(FULL,ev,arms)
    pairs=[('contrast_source','coverage'),('contrast_source','contrast_direct'),('contrast_source','random')]
    agreed={k:first[k] if first[k]==second[k] else 'unknown' for k in first}
    both={}
    for title,labels in [('primary',first),('secondary',second),('agreement_only',agreed)]:
        both[title]={cond:evaluate(p,labels,arms,pairs,title+cond) for cond,p in [('original',previous),('full',new)]}
    rows=[{'task':k[0],'query':k[1],'primary':first[k],'secondary':second[k],
        'methods':{a:{'old':previous[k,a]['state'],'full':new[k,a]['state'],'full_reason':new[k,a]['reason'],'full_evidence':new[k,a]['source_event_ids']} for a in arms}} for k in sorted(first)]
    save(FULL/'paired_projection_results.json',{'comparisons':both,'cases':rows,'bindings':{str(p.relative_to(EXP)):sha(p) for p in [*files.values(),BASE/'analysis_plan.json',FULL/'predictions.lock.json']}})
def main():
    p=argparse.ArgumentParser();p.add_argument('stage',choices=['plan','bank','fresh']);args=p.parse_args()
    if args.stage=='plan':
        save(BASE/'analysis_plan.json',{'script_sha256':sha(__file__),'paired_statistic_sha256':sha(V1/'paired_analysis.py'),
          'primary':'Fresh tasks use full C/R grid and original fixed primary reader. Bank is retrospective projection repair; retain all rows, four arms, original references, first/repeat/agreed incl. unknown. Bank repeated calls do not identify projection-specific causal effects independent of model noise.'})
    else:
        if sha(__file__)!=load(BASE/'analysis_plan.json')['script_sha256']:raise ValueError('Changed analysis')
        (bank if args.stage=='bank' else fresh)()
if __name__=='__main__':main()
