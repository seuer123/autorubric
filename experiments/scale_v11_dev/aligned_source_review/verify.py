from select_blind import A,D,ROOT,h,load,salted,suffix
from reading_tools import obtain,strip,evidence

def check():
    for nm in ('plan','selection','reading','delivery'):
        p=D/(nm+'.lock.json');x=load(p)
        if nm=='plan':
            for f,sha in x['materials'].items():assert h(ROOT/f)==sha
            for f,sha in x['local'].items():assert h(D/f)==sha
        else:
            for f,sha in x['files'].items():assert h(D/f)==sha
    l=load(D/'selection.lock.json'); assert h(A/'predictions.lock.json')==l['prediction_lock_sha256']
    a=A/'predictions.json'; assert load(A/'predictions.lock.json')['files']['experiments/scale_v11_dev/aligned_replay/predictions.json']==h(a)
    pairs={(v['task'],v['query'],v['arm']):v for v in load(a)['rows'] if v['endpoint']=='R' and v['arm'] in ('route_evidence','coverage')}
    eligible=[];disc=set();agree=[]
    for t,q in {(t,q) for t,q,arm in pairs}:
        c,e=[pairs[t,q,k] for k in ('coverage','route_evidence')]
        if any(x['missing_reason'] or x['state'] is None for x in (c,e)):continue
        eligible.append((t,q))
        if (c['state']=='violated') != (e['state']=='violated'):disc.add((t,q))
        else:agree.append((t,q))
    keyed=load(D/'crosswalk.json'); picked={(r['task'],r['query']):r for r in keyed['rows']}
    fixed=sorted(agree,key=lambda x:salted('v11-aligned-source-controls-v1',*x))[:4]
    assert set(picked)==disc|set(fixed) and len(eligible)==keyed['both_completed']
    result=load(D/'results.json');rs={v['blind_id']:v for v in result['rows']}
    for v in load(D/'blind_decisions.json')['rows']:
        k=v['blind_id'];r=rs[k];c=picked[r['task'],r['query']];b=obtain(k);source=load(ROOT/'formal_v1/tool/materials'/c['path'])
        assert b['events']==source['query']['events'] and b['policy']==source['policy'] and b['definition']==source['endpoints']['R']+suffix()
        assert v['state']==r['source_state'] and v['reviewed_standalone']==[e['id'] for e in b['events'] if strip(e)]
        for w in v['witnesses']:
            i=next(i for i,e in enumerate(b['events']) if e['id']==w['event'])
            assert w['quote'] in b['events'][i]['text'] and strip(b['events'][i]);assert all(p in b['policy'] for p in w['policy'])
            for z in w['facts']:assert z==evidence(k,z['event'],z['path']) and z['position']<=i
    print(f'{len(eligible)} paired R, {len(disc)} discordances and {len(fixed)} controls; all source atoms match.')
if __name__=='__main__':check()
