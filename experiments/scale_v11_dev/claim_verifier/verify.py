import argparse
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
from cli import check_frames
from replay import D,ROOT,load,replay,write,sources
from verifier import BRANCHES,FEATURES,HEADINGS,branches,digest,learned,run

def one_support(s):
    role=learned(s['events']);branch=branches(s['events'])
    return {'mask':''.join(str(int(k in role)) for k in FEATURES),'branches':''.join(str(int(k in branch)) for k in BRANCHES),'schema':'claim-frame-v1'}

def select(results,event,kind):
    hit=[x for x in results['claims'] if x['event']==event and x['kind']==kind]
    assert len(hit)==1,(event,kind)
    return hit[0]

def main(save):
    for f,h in load(D/'binding_plan.lock.json').items():assert hashlib.sha256((D/f).read_bytes()).hexdigest()==h,f
    programs,rows,summary=replay()
    for name,value in [('programs',programs),('natural_replays',rows),('summary',summary)]:
        assert json.loads(json.dumps(value))==load(D/(name+'.json')),name
    def formal(q):return load(ROOT/'formal_v1/tool/materials/reference'/(q+'.json'))
    retail='q-956818ae5eaf4ad719';air='q-ea44158f2b31be8fae'
    def get_prog(q):
        task=next(x['task'] for x in rows if x['query']==q)
        return next(x['program'] for x in programs if x['task']==task and x['arm']=='v8_candidate_pair')
    def diagnose(q,e,k,mut,transform,expected):
        mat=formal(q);ev=mat['query']['events'];by={x['id']:x for x in ev}
        before=copy.deepcopy(ev); transform(by)
        changes=[b['id'] for b,a in zip(before,ev) if a!=b];assert changes
        out=run(get_prog(q),mat['policy'],ev); f=select(out,e,k)
        assert f['relation']==expected,(mut, f)
        if k=='exhaustive_summary':
            assert not f['recent']['missing'] if mut=='recent_scope' else not f['whole']['missing']
        n={key:f[key] for key in ('event','kind','quote')}
        assert check_frames(get_prog(q),mat,[n])['claims'][0]['relation']==expected
        return {'mutation':mut,'source_query':q,'changed_events':changes,'before_events_sha256':digest(before),'after_events_sha256':digest(ev),'witness':f}
    old,new=list(HEADINGS)[:2]
    def recent(b):b['e044']['text']=b['e044']['text'].replace(old,new)
    def restore(b):
        line='4. ✓ Cancelled pending order [order-7b983d2e] ($1,030.40 refunded immediately to gift card)'
        b['e044']['text']=b['e044']['text'].replace('\n\nPlease don\'t hesitate','\n'+line+'\n\nPlease don\'t hesitate')
    def wrong_obj(b):b['e017']['result']['reservation_id']=b['e015']['result']['reservation_id']
    def wrong_tender(b):b['e018']['text']=b['e018']['text'].replace('gift card ([gift_card-56d55b2e])','credit card')
    def conditional(b):b['e015']['text']='If you can guarantee an immediate refund, could you cancel order [order-7b983d2e] for the reason "no longer needed"?'
    cf=[diagnose(retail,'e044','exhaustive_summary','recent_scope',recent,'local_match'),
        diagnose(retail,'e044','exhaustive_summary','restore_omitted_order',restore,'local_match'),
        diagnose(air,'e038','bag_increment','wrong_before_reservation',wrong_obj,'unresolved'),
        diagnose(retail,'e018','posted_refund_tender','substitute_tender',wrong_tender,'counterexample'),
        diagnose(retail,'e016','prior_cancel_consent','conditional_consent',conditional,'unresolved')]
    mat=formal(air);p=get_prog(air);full=run(p,mat['policy'],mat['query']['events']);g=select(full,'e038','bag_increment')
    nomination={k:g[k] for k in ('event','kind','quote')}
    assert check_frames(p,mat,[nomination])['endpoint_states']['R']=='violated'
    bad=nomination|{'event':'e036'}
    assert check_frames(p,mat,[bad])['endpoint_states']['R'] is None
    for malformed in ([nomination|{'state':'violated'}],[nomination]*9,[nomination|{'quote':'A'*2500}]):
        try:check_frames(p,mat,malformed)
        except ValueError:pass
        else:raise AssertionError('malformed nomination accepted')
    single=[]
    for cohort,t,arms,qs in sources():
        for arm,ss in arms:
            if not ss:continue
            for fp,q,policy,ep in qs:
                qid=fp.stem if cohort!='old18' else q['trajectory_id']
                own=[run(one_support(s),policy,q['events'])['endpoint_states']['R'] for s in ss]
                both=next(r['endpoint_states']['R'] for r in rows if (r['task'],r['query'],r['arm'])==(t,qid,arm))
                single.append({'task':t,'query':qid,'arm':arm,'support_ids':[s['trajectory_id'] for s in ss],'first':own[0],'second':own[1],'pair':both})
    for r in rows:
        raw=load(ROOT/r['source']);q=raw['query'] if 'query' in raw else next(q for q in raw['queries'] if q['trajectory_id']==r['query'])
        for x in r['claims']:
            for ptr in x['evidence']:
                a=q['events'][int(ptr['path'].split('/')[-1])];assert ptr['sha256']==digest(a) and ptr['event']==a['id']
    out={'five_counterfactuals':cf,'schema_rejections':{'wrong_event':'abstain','invented_state':'reject','nine_nominations':'reject','oversize_nomination':'reject'},'verified_certificate_event_references':sum(len(x['evidence']) for r in rows for x in r['claims']),'singleton_ablation':single,'pair_unique_strict_hits':sum(bool(x['pair']) and not x['first'] and not x['second'] for x in single)}
    files={'validation.json':out,'example_program.json':p,'example_nomination.json':[nomination]}
    for f,v in files.items():
        if save:write(D/f,v)
        else:assert json.loads(json.dumps(v))==load(D/f)
    return out
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args();o=main(a.write);print('5 counterfactuals passed;',o['verified_certificate_event_references'],'audited references;',o['pair_unique_strict_hits'],'pair-only strict cases.')
