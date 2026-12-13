"""Join hand-recorded votes after sealing. Standard library only."""
from judge import D,V,rows,sha,plan,order
from collections import Counter
import csv,sys,hashlib
sys.path.insert(0,str(V))
from analyze import diff

def write(name, records):
    with (D/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(records)

def load(suffix,n):
    d={}
    for f in sorted(D.glob('*.'+suffix)):
        for l in f.read_text().splitlines():
            k,*v=l.split(' ',n)
            assert len(v)==n and k not in d
            d[k]=v
    return d

def main():
    for line in (D/'sealed.sha256').read_text().splitlines():
        digest,fn=line.split()
        assert sha((D/fn).read_text())==digest
    data=plan()
    first=load('txt',2)
    check=load('review',3)
    assert len(data)==325 and data.keys()==first.keys()==check.keys()
    assert len({r['query'] for r in data.values()})==325
    # Conservative sensitivity set for prior discussion, example rows or status logs.
    exposed={'web-387','web-367','tau-airline-44','tau-retail-110'}
    exposed.update('django__django-'+k for k in '14311 11087 11149 15863 12308 12419 12406 14608 11133 16100 15741 16631 16819 16661 17029 16454 10097 11400 11532 16493 16136 15851 11880 11820 16255 15563 11276 12262 16139 13837 13315 14725 15277 13401 13028 11749 10999 15561 13023 14170 13933 13363 13964 12663 14351 14999 13033'.split())
    hashes={r['token']:r for r in rows(V/'hashes.csv')}
    refs={r['token']:r for r in rows(V/'cases.csv') if r['split']!='bridge'}
    excluded={r['task']:r['reason'] for r in rows(V/'django_final.csv') if r['status']=='unknown'}
    out=[]
    for k,p in data.items():
        t=p['token']; ref=refs.get(t)
        assert (ref and ref['task']==p['task']) or (ref is None and p['task'] in excluded)
        pred,note=first[k]
        x,y,reason=check[k]
        assert pred in ('0','1','0?','1?') and {x,y}<={'0','1'}
        assert (reason=='-')==(x==y==pred[0])
        if (V/'private').exists() and (V/'private/inputs').exists():
            for sub,name,col in [('inputs','query','input_query'),('results','rules','output_rules')]:
                f=V/'private'/sub/t/(name+'.json')
                assert hashlib.sha256(f.read_bytes()).hexdigest()==hashes[t][col]
        votes=dict(zip(order(p),[int(x),int(y)]))
        out.append(dict(id=k,split=p['split'],task=p['task'],token=t,direct=int(pred[0]),B=votes['B'],A=votes['A'],
                        low=int('?' in pred),first_rubric=order(p)[0],note=note,revision=reason,
                        target=int(ref['target']) if ref else '',strict=int(ref['strict']) if ref else 0,
                        prior_context=int(p['task'] in exposed),reference=ref['reference'] if ref else excluded[p['task']]))
    write('votes.csv',out)
    scored=[r for r in out if r['target']!='']
    assert Counter(r['split'] for r in scored)=={'tau':105,'web':136,'coding':80}
    write('changes.csv',[r for r in scored if r['revision']!='-'])
    stats=[];tests=[]
    for s in ('tau','web','coding'):
        group=[r for r in scored if r['split']==s]
        sets={'all':group,'strict':[r for r in group if r['strict']],
              'without_flagged':[r for r in group if not r['prior_context']]}
        if s=='coding':
            sets['nonempty']=[r for r in group if r['reference']!='no_change']
        for subset,g in sets.items():
            for a in ('direct','B','A'):
                tp,tn,fp,fn=[sum((r['target'],r[a])==(i,j) for r in g) for i,j in ((1,1),(0,0),(0,1),(1,0))]
                assert tp+tn+fp+fn==len(g)
                stats.append(dict(split=s,subset=subset,arm=a,n=len(g),correct=tp+tn,acc=round((tp+tn)*100/len(g),2),
                                  tp=tp,tn=tn,fp=fp,fn=fn,balanced=round(50*(tp/(tp+fn)+tn/(tn+fp)),2)))
            for a,b in [('B','direct'),('A','direct'),('A','B')]:
                tests.append(dict(split=s,subset=subset,**diff(g,a,b)))
    main_tests=sorted([t for t in tests if t['subset']=='all' and t['b']=='direct'],key=lambda v:v['p'])
    adjusted=0
    for i,t in enumerate(main_tests):
        adjusted=max(adjusted,min(1,(len(main_tests)-i)*t['p']))
        t['holm']=adjusted
    write('scores.csv',stats)
    write('pairs.csv',tests)

if __name__=='__main__':main()
