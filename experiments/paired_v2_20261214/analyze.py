"""Join sealed outputs to test or task-state references, with paired inference."""
from prepare import *
from math import comb,sqrt
from random import Random
from collections import Counter
from statistics import mean

ARMS=['direct','A','B']
N={'tau':105,'bridge':16,'web':136,'coding':84}
def inputs():
    tau={r['job_id']:r for r in table(OLD/'tau_outcomes.csv') if r['role']=='query'}
    web={r['task_id']:r for r in table(OLD/'web/tasks.csv')}
    code={r['task']:r for r in table(ROOT/'django_final.csv')} if (ROOT/'django_final.csv').exists() else {}
    rows=[];stats=Counter();errs=Counter()
    for j in table(ROOT/'plan.csv'):
        d,s,t=j['domain'],j['split'],j['task']
        folder=P/'results'/j['token']
        if not (folder/'judgments.json').exists():continue
        data=read(folder/'judgments.json')
        assert data['version']==sha((ROOT/'infer.py').read_text())
        stats[s]+=1
        if d=='tau':
            r=tau[j['query']]
            assert r['task_id']==t and r['main']=='1'
            status=r['outcome']
            strict=r['artifact_match']=='1' and r['receipt_opaque']==r['receipt_mismatch']==r['reply_hidden']=='0'
            reason=r['reason']
        elif d=='web':
            r=web[t];status=r['query'];strict=r['strict']=='1';reason=r['rule']
        else:
            path=P/'functional'/t/'result.json'
            if t in code:r=code[t]
            elif (P/'verified'/t/'result.json').exists():r=read(P/'verified'/t/'result.json')
            elif path.exists():r=read(path)
            else:continue
            if r.get('version')!=sha((ROOT/'django_eval.py').read_text()):continue
            assert r['query']==j['query']
            status=r['status'];reason=r['reason']
            strict=int(r['base_fails'])==int(r['targets'])
            if status=='unknown':
                errs[reason]+=1
                continue
        assert status in ('pass','fail')
        v=dict(split=s,task=t,token=j['token'],target=int(status=='pass'),strict=int(strict),reference=reason)
        rules=read(folder/'rules.json')
        for arm in ARMS:
            out=data['scores'][arm];v[arm]=out['decision'];v[arm+'_margin']=out['yes_minus_no']
            v[arm+'_tokens']=out['tokens']
            if arm!='direct':
                v[arm+'_generation']=rules[arm]['prompt_tokens']+rules[arm]['n']
                v[arm+'_rule_hash']=sha(rules[arm]['text'])
        rows.append(v)
    return rows,stats,errs
def ratio(a,b):return round(100*a/b,3) if b else ''
def diff(group,a,b):
    v=[int(r[a]==r['target'])-int(r[b]==r['target']) for r in group]
    n=len(v);w=v.count(1);l=v.count(-1);k=w+l
    p=min(1.,2*sum(comb(k,i) for i in range(min(w,l)+1))/2**k)
    rng=Random(20261214)
    draws=sorted(sum(rng.choices(v,k=n)) for i in range(5000))
    return dict(a=a,b=b,n=n,wins=w,losses=l,ties=n-w-l,delta_pp=ratio(sum(v),n),lo=ratio(draws[124],n),hi=ratio(draws[4874],n),p=p,holm='')
def auc(group,arm):
    pos=[r[arm+'_margin'] for r in group if r['target']]
    neg=[r[arm+'_margin'] for r in group if not r['target']]
    return ratio(sum((a>b)+0.5*(a==b) for a in pos for b in neg),len(pos)*len(neg))
def summarize(rows):
    scores=[];comparisons=[]
    for domain in N:
        for sub in ('all','strict','nonempty','empty','airline','retail'):
            if sub in ('nonempty','empty') and domain!='coding':continue
            if sub in ('airline','retail') and domain!='tau':continue
            group=[r for r in rows if r['split']==domain and (sub=='all' or sub=='strict' and r['strict'] or
                    sub=='nonempty' and r['reference']!='no_change' or sub=='empty' and r['reference']=='no_change' or
                    sub in ('airline','retail') and r['task'].startswith('tau-'+sub+'-'))]
            if not group:continue
            n=len(group)
            for arm in ARMS:
                tp,tn,fp,fn=[sum(r['target']==i and r[arm]==j for r in group) for i,j in [(1,1),(0,0),(0,1),(1,0)]]
                correct=tp+tn
                bal=round(50*(tp/(tp+fn)+tn/(tn+fp)),3) if (tp+fn)*(tn+fp) else ''
                scores.append(dict(split=domain,subset=sub,arm=arm,n=n,correct=correct,acc=ratio(correct,n),
                     balanced=bal,auc=auc(group,arm),tp=tp,tn=tn,fp=fp,fn=fn,miss_pct=ratio(fp,fp+tn),penalty_pct=ratio(fn,tp+fn),
                     avg_input=round(mean(r[arm+'_tokens'] for r in group),1),
                     avg_rule_cost_tokens=round(mean(r.get(arm+'_generation',0) for r in group),1)))
            for a,b in [('A','direct'),('B','direct'),('A','B')]:
                comparisons.append(dict(split=domain,subset=sub,**diff(group,a,b)))
    primary=sorted([x for x in comparisons if x['split']!='bridge' and x['subset']=='all' and x['b']=='direct'],key=lambda x:x['p'])
    running=0
    for i,x in enumerate(primary):
        running=max(running,min(1.,x['p']*(6-i)))
        x['holm']=running
    return scores,comparisons
def supplementary(rows):
    out=[]
    for row in rows:
        f=P/'results'/row['token']/'counter.json'
        if not f.exists():continue
        d=read(f)
        assert d['version']==sha((ROOT/'counterbalance.py').read_text())
        r=row.copy()
        for a,x in d['scores'].items():
            r[a]=x['decision']
            r[a+'_margin']=x['margin']
            r[a+'_forward']=int(x['first']>0)
            r[a+'_reverse']=int(x['second']>0)
        out.append(r)
    return out
def compute():
    rows,stats,errs=inputs()
    scores,comparisons=summarize(rows)
    print('predicted',dict(stats),'code exclusions',dict(errs))
    for s in N:print(s,[(r['arm'],r['correct'],r['n'],r['fp'],r['fn']) for r in scores if r['split']==s and r['subset']=='all'])
    extra=supplementary(rows)
    base=ROOT if stats==N and len(extra)==len(rows) and (ROOT/'django_final.csv').exists() else P
    write(base/'cases.csv',rows);write(base/'scores.csv',scores);write(base/'differences.csv',comparisons)
    if extra:
        second,changes=summarize(extra)
        write(base/'counter_cases.csv',extra)
        write(base/'counter_scores.csv',second);write(base/'counter_differences.csv',changes)
    return base,stats,errs
if __name__=='__main__':compute()
