from bind import *
RELEASE='189d223e4978f05110f19ab5fc848c417bcb32879f3514d3286907cdfffaf583'
def streams():
    q=BASE/'query_a';lp=q/'release.lock.json';assert sha(lp)==RELEASE
    l=read(lp); allowed=registration()['tasks'];out={}
    assert set(l['files'])=={t+'.json' for t in allowed}
    for f,h in l['files'].items():
        assert '/' not in f
        p=q/f;assert sha(p)==h
        d=read(p);assert d['task'] in allowed and f==d['task']+'.json'
        assert d['view']['id']=='current'
        out[d['task']]=(p,h,d)
    return out
if __name__=='__main__':
    for t,(p,h,d) in streams().items():
        print(t,d['query'],repr(d['goal']))
        print(d['source_binding'].keys())
        for i,r,x in d['view']['events']:print(i,r,x)
