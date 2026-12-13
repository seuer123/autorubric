"""Independent vote/label checks and pooled exploratory summaries."""
from judge import D,V,plan,rows,order
from score import diff,write
from collections import Counter

def check():
    votes=rows(D/'votes.csv')
    ref={r['task']:r for r in rows(V/'cases.csv') if r['split']!='bridge'}
    todo=plan()
    assert len(votes)==len(set(r['id'] for r in votes))==len(todo)==325
    direct={};review={}
    for f in D.glob('*.txt'):
        for l in f.read_text().splitlines():
            k,p,n=l.split(' ',2)
            direct[k]=int(p[0])
    for f in D.glob('*.review'):
        for l in f.read_text().splitlines():
            k,x,y,n=l.split(' ',3)
            review[k]=dict(zip(order(todo[k]),map(int,(x,y))))
    sample=[]
    for r in votes:
        k=r['id']
        assert int(r['direct'])==direct[k]
        assert {a:int(r[a]) for a in 'AB'}==review[k]
        if not r['target']:
            assert r['task'] not in ref
            continue
        assert r['target']==ref[r['task']]['target']
        sample.append({**r,**{a:int(r[a]) for a in ('direct','A','B','target')}})
    assert set(r['task'] for r in sample)==set(ref) and len(sample)==321
    for s in rows(D/'scores.csv'):
        g=[r for r in sample if r['split']==s['split'] and
           {'all':True,'without_flagged':r['prior_context']=='0','strict':r['strict']=='1',
            'nonempty':r['reference']!='no_change'}[s['subset']]]
        matrix=Counter((r['target'],r[s['arm']]) for r in g)
        assert [matrix[i] for i in [(1,1),(0,0),(0,1),(1,0)]]==[int(s[k]) for k in ['tp','tn','fp','fn']]
        assert len(g)==int(s['n']) and sum(r['target']==r[s['arm']] for r in g)==int(s['correct'])
    out=[]
    for subset,g in [('all',sample),('without_flagged',[r for r in sample if r['prior_context']=='0']),
                     ('high_confidence',[r for r in sample if r['low']=='0']),
                     ('without_web126',[r for r in sample if r['task']!='web-126'])]:
        correct={k:sum(r['target']==r[k] for r in g) for k in ('direct','B','A')}
        for a,b in [('A','direct'),('B','direct'),('A','B')]:
            d=diff(g,a,b)
            assert d['wins']-d['losses']==correct[a]-correct[b]
            out.append(dict(subset=subset,**correct,**d))
    write('pooled.csv',out)
    print('Checked',len(votes),'votes across three arms,',len(sample),'scored queries')
if __name__=='__main__':check()
