"""Access only the two locked historical inputs for this diagnostic."""
from pathlib import Path
from collections import Counter
import json,hashlib,sys
D=Path(__file__).resolve().parent;E=D.parents[1];B=E/'scale_v6_dev/baseline_errors';T=E/'formal_v1/tool'
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def key(r):return tuple(r[k] for k in ('task','query','endpoint'))
def inventory():
    plan=load(D/'plan.json');ext=load(D/'extension_plan.json')
    assert sha(D/'plan.json')==load(D/'plan.lock.json')['sha256'] and sha(D/'extension_plan.json')==load(D/'extension_plan.lock.json')['sha256']
    for p,h in (plan['sources']|ext['sources']).items():assert sha(E/p)==h,p
    for f,lock in [(T/'study/predictions.json',T/'study/predictions.lock.json'),(T/'reference/study/labels.json',T/'reference/study/reference.lock.json')]:
        assert sha(f)==load(lock)['files'][str(f.relative_to(E.parent))]
    pred={key(r):r for r in load(T/'study/predictions.json')['rows'] if r['arm']=='coverage' and r['endpoint']=='R'}
    ref={key(r):r for r in load(T/'reference/study/labels.json')['rows'] if r['endpoint']=='R'}
    fn={k for k,v in pred.items() if v['state'] not in ('violated',None) and ref[k]['state']=='violated'}
    fp={k for k,v in pred.items() if v['state']=='violated' and ref[k]['state'] in ('satisfied','not_applicable')}
    uk={k for k,v in pred.items() if v['state']=='violated' and ref[k]['state']=='unknown'}
    audit=load(B/'scope_audit.json');census=Counter((ref[k]['state'],('missing' if p['state'] is None else 'flagged' if p['state']=='violated' else 'unflagged')) for k,p in pred.items())
    assert len(pred)==len(ref)==94 and not fp and len(uk)==6 and len(fn)==11
    assert set(key(r) for r in audit['rows'] if r['endpoint']=='R' and not r['technical_missing'])==fn
    assert {key(r) for r in ext['cases']}==uk
    src={}
    for r in audit['rows']:
        if r['endpoint']!='R' or r['technical_missing']:continue
        p=B/'inputs'/(r['alias']+'.json');s=load(p);src[r['alias'][:8]]=(key(r),p,s['events'],s['policy'],'historical_FN',r)
    for i,r in enumerate(ext['cases'],1):
        p=E/r['source'];s=load(p);src['extra'+str(i)]=(key(r),p,s['query']['events'],s['policy'],'reference_unknown_flagged',None)
    return src,{'original_94_R':{'|'.join(k):v for k,v in sorted(census.items())},'FN_with_forecast':len(fn),'FP':len(fp),'reference_unknown_flagged_not_FP':len(uk)}
if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('case');parser.add_argument('--all',action='store_true');parser.add_argument('--events',nargs='*');parser.add_argument('--raw',action='store_true');args=parser.parse_args()
    x=inventory()[0][args.case]
    for v in x[2]:
        if args.events and v['id'] not in args.events:continue
        if args.raw:print(v);continue
        if v['role'] in ('assistant','user') and not v.get('tool'):print(v['id'],v['role'],v.get('text',''))
        elif not v.get('tool'):continue
        elif args.all or args.events:
            out=v.get('result',v.get('arguments',{}))
            if isinstance(out,dict):out={k:w for k,w in out.items() if k in ('status','order_id','reservation_id','payment_history','return_payment_method_id','exchange_payment_method_id','cabin')}
            if isinstance(out,list):out=str(out)[:80]
            print(v['id'],v['role'],v['tool'],out)
