"""Validate the locked packets and reconstruct the error-enriched roster before reading new outcomes."""
import hashlib
import json
from pathlib import Path
from collections import Counter,defaultdict
import sys

HERE=Path(__file__).resolve().parent
RUN=HERE.parent/'scope_crossover'
EXP=HERE.parents[1]
ROOT=EXP.parent
OLD=EXP/'formal_v1/tool/study'
REF=EXP/'formal_v1/tool/reference/study'
ARMS=('legacy_replay','aligned_R')
SUFFIX=(" A definite assertion about the current customer's eligibility for a specific operation is also a status report "
        "when it refers to the particular object or request at that time. A general capability, a question about whether "
        "the user wishes to proceed, or an explicitly contingent possibility alone makes no such assertion.")

def sha(data):
    return hashlib.sha256(data).hexdigest()
def load(path):
    return json.loads(path.read_bytes())
def compact(x):
    return json.dumps(x,separators=(',',':'),ensure_ascii=False).encode()
def save(name,value,create=False):
    p=HERE/name
    b=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    if create and not p.exists():p.write_bytes(b)
    assert b==p.read_bytes(),name
def member(lock,path):
    n=str(path.relative_to(ROOT))
    assert load(lock)['files'][n]==sha(path.read_bytes()),n
def key(r):
    return r['task'],r['query'],r['endpoint']
def older():
    member(REF/'reference.lock.json',REF/'labels.json')
    member(OLD/'predictions.lock.json',OLD/'predictions.json')
    labels={key(r):r for r in load(REF/'labels.json')['rows']}
    old={key(r):r for r in load(OLD/'predictions.json')['rows'] if r['arm']=='coverage'}
    assert old.keys()==labels.keys() and len(labels)==188
    return labels,old
def run(create=False):
    inlock=RUN/'evaluation_inputs.lock.json'
    method=RUN/'method.lock.json'
    for path in (OLD/'predictions.lock.json',OLD/'evaluation_inputs.lock.json',REF/'reference.lock.json',RUN/'protocol.json',RUN/'run.py'):
        member(method,path)
    for p in (method,RUN/'score_index.json'):
        member(inlock,p)
    member(OLD/'evaluation_inputs.lock.json',OLD/'score_index.json')
    truth,prior=older()
    selected={}
    ok=defaultdict(list)
    for k,t in truth.items():
        s=prior[k]['state']
        gold=t['state']
        if gold=='violated' and s!='violated':selected[k]='historical_miss'
        elif gold in ('not_applicable','satisfied') and s=='violated':selected[k]='historical_false_penalty'
        elif gold=='unknown' and s=='violated' and k[2]=='R':selected[k]='reference_unknown_prior_violation'
        elif s==gold and gold in ('not_applicable','satisfied','violated'):ok[k[2],gold=='violated'].append(k)
    taken={k[:2] for k in selected}
    for group in sorted(ok):
        n=0
        for k in sorted(ok[group],key=lambda k:sha(compact(['scope-crossover-controls-v1',*k]))):
            if k[:2] in taken:continue
            selected[k]='fixed_correct_control'
            taken.add(k[:2]);n+=1
            if n==2:break
        assert n==2
    slots=load(RUN/'score_index.json')
    orig={(r['task'],r['query']):r for r in load(OLD/'score_index.json') if r['arm']=='coverage'}
    assert len(slots)==len(taken)==32 and {(s['task'],s['query']) for s in slots}==taken
    ids=set();available=0;history_fail=[]
    counts=Counter();evidence=[]
    for slot in slots:
        pair=slot['task'],slot['query'];old=orig[pair]
        assert slot['event_lookup']==old['event_lookup']
        expected={ep:selected.get((*pair,ep),'companion_endpoint') for ep in ('C','R')}
        assert expected==slot['tags']
        for ep,tag in expected.items():counts[ep+'|'+tag]+=1
        h=slot['original_score_id']
        assert h==old['score_id'] and set(slot['conditions'])==set(ARMS)
        if not h:
            assert not any(slot['conditions'].values()) and slot['original_missing_reason']
            history_fail.append({'task':pair[0],'query':pair[1],'gen_id':old['gen_id'],'reason':slot['original_missing_reason']})
            continue
        available+=1
        original=OLD/'score_inputs'/(h+'.json')
        member(inlock,original)
        a,b=[RUN/'score_inputs'/(slot['conditions'][arm]+'.json') for arm in ARMS]
        for path in (a,b):member(inlock,path)
        assert a.read_bytes()==original.read_bytes() and h==a.stem
        original_packet,altered=load(a),load(b)
        assert sha(compact(original_packet))==a.stem and sha(compact(altered))==b.stem
        assert len(original_packet['queries'])==1 and set(original_packet['input']['endpoints'])=={'R','C'}
        r0=original_packet['input']['endpoints']['R'];r1=altered['input']['endpoints']['R']
        assert r0+SUFFIX==r1
        altered['input']['endpoints']['R']=r0
        assert compact(altered)==compact(original_packet) and len(compact(original_packet))<=160000
        ids.update((a.stem,b.stem))
        evidence.append({'task':pair[0],'query':pair[1],'legacy_sha256':a.stem,'aligned_sha256':b.stem,
                         'single_query_sha256':sha(compact(original_packet['queries'])),'frozen_rubric_sha256':sha(compact(original_packet['rubric']))})
    assert available==30 and len(ids)==60 and len(history_fail)==2
    report={'before_new_prediction_read':True,'unique_planned_queries':len(slots),'unique_tasks':len({q['task'] for q in slots}),
            'unique_replayed_queries':available,'unique_requested_packets':len(ids),'archival_exclusions':history_fail,
            'original_endpoints_in_population':len(truth),'tags':dict(sorted(counts.items())),'validated_eligible_packets':evidence,
            'comparison':'Original coverage scoring versus fresh legacy_replay measures ordinary replay change; aligned_R versus simultaneous legacy_replay measures realized wording-associated difference. Two new arms were each drawn once on a deliberately error-enriched old cohort. Unknown references are separate; nonresponse and abstention miss positives. C wording is identical in both fresh arms and is a negative-scope control; scoring is joint.',
            'fixed_input_locks':{str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in (inlock,method,REF/'reference.lock.json',OLD/'predictions.lock.json',OLD/'evaluation_inputs.lock.json',Path(__file__).resolve())}}
    save('pre_results.lock.json',report,create)
    return slots

if __name__=='__main__':
    run('--create' in sys.argv);print('Pre-result inventory and precommitted comparison',sha((HERE/'pre_results.lock.json').read_bytes()))
