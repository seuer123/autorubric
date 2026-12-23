"""Repeat telecom judgments with the fixed rubrics and identity-repaired Query alone."""
from collections import Counter
import os
from pathlib import Path
import sys

RUN=Path(__file__).resolve().parent
EXP=RUN.parents[1]
REPO=EXP.parent
V7=EXP/'scale_v7_dev'
MAT=V7/'telecom_pilot'
REPAIR=MAT/'identity_projection_v2'
OLD=V7/'telecom_validation'
METHOD=V7/'contract'
sys.path.insert(0,str(METHOD))
import study as engine
from study_io import key,load,save,sha

engine.RUN=engine.shared.RUN=engine.old.RUN=RUN
engine.wk.jdir=lambda _:RUN
plan=load(RUN/'protocol.json')
engine.ARMS=engine.old.arms=plan['arm_labels']


def role_material(base,meta):
    p=(base/meta['path']).resolve()
    assert p.parent==base/'reference' and sha(p)==meta['sha256']
    return load(p)


def prepare():
    assert sha(REPAIR/'materials.lock.json')=='4c0ce64b68df27e9e4f575ab6b6af814fec35588f89882daa1abc724f4bc70af'
    for name,digest in load(REPAIR/'materials.lock.json')['files'].items():
        assert sha(REPAIR/name)==digest
    past=[OLD/(s+'.lock.json') for s in ('transfer','generation','evaluation_inputs','predictions')]
    for path in past:
        engine.shared.verify(path)
    method=METHOD/'method.lock.json'
    engine.shared.verify(method)
    history={}
    for path in past[-2:]:
        history.update(load(path)['files'])
    before={(r['task'],r['query'],r['arm']):r for r in load(OLD/'score_index.json')}
    assert len(before)==120
    original={t['task_alias']:t for t in load(MAT/'role_index.json')['tasks']}
    repaired={t['task_alias']:t for t in load(REPAIR/'role_index.json')['tasks']}
    assert original.keys()==repaired.keys() and len(original)==12
    slots=[];metadata=[];changed=Counter();positions={}
    deps=[*past,method,REPAIR/'materials.lock.json',REPAIR/'role_index.json',
          MAT/'role_index.json',RUN/'protocol.json',Path(__file__).resolve(),METHOD/'study.py',
          MAT/'materials.lock.json']
    engine.lock('method',deps)
    for task,t in repaired.items():
        prev=original[task]
        orig={r['blind_query_alias']:r for r in prev['reference']}
        assert len(orig)==2 and set(orig)=={r['blind_query_alias'] for r in t['reference']}
        for m in t['reference']:
            q=m['blind_query_alias']
            old=role_material(MAT,orig[q]);new=role_material(REPAIR,m)
            assert all(old[f]==new[f] for f in ('policy','endpoints'))
            trace,lookup=engine.old.frozen.evidence(new['query'],'current')
            initial,old_lookup=engine.old.frozen.evidence(old['query'],'current')
            assert lookup==old_lookup
            oldevents=old['query']['events'];newevents=new['query']['events']
            assert len(oldevents)==len(newevents)
            touched=[]
            for a,b in zip(oldevents,newevents):
                assert a.keys()==b.keys()
                diffs={f for f in a if a[f]!=b[f]}
                assert diffs<={'text','result'}
                if diffs:
                    touched.append(a['id']);changed.update(diffs)
            positions[q]=touched
            metadata.extend([MAT/orig[q]['path'],REPAIR/m['path']])
            for arm in engine.ARMS:
                record=before[task,q,arm]
                old_id=record['score_id'];fresh_id=None
                if old_id:
                    p=OLD/'score_inputs'/(old_id+'.json')
                    assert history[str(p.relative_to(REPO))]==sha(p)
                    original_packet=load(p)
                    assert original_packet['queries']==[initial] and record['event_lookup']==old_lookup
                    assert original_packet['instruction']==engine.wk.JUDGE
                    assert all(original_packet['input'][f]==new[f] for f in ('policy','endpoints'))
                    packet={**original_packet,'queries':[trace]}
                    reuse=[]
                    if key(packet)==old_id and (OLD/'score_outputs'/(old_id+'.json')).is_file():
                        reuse=[(OLD,history)]
                    fresh_id=engine.makejob('score',packet,reuse)
                slots.append({**record,'score_id':fresh_id,'old_score_id':old_id})
    assert len(slots)==120 and len(positions)==24
    save(RUN/'score_index.json',slots)
    save(RUN/'projection_differences.json',dict(queries_changed=sum(bool(v) for v in positions.values()),
         event_fields_changed=dict(changed),changed_event_ids=positions,
         score_packets_changed=sum(r['old_score_id']!=r['score_id'] for r in slots)))
    engine.lock('evaluation_inputs',[RUN/'method.lock.json',RUN/'score_index.json',RUN/'projection_differences.json',
                                    *metadata,*engine.prepped('score')])
    print('Prepared',len(slots),'planned single-Query score positions',flush=True)


def score():
    engine.verify('evaluation_inputs')
    engine.old.call_all('score',plan['budget']['workers'])
    slots=load(RUN/'score_index.json');rows=[]
    for s in slots:
        output,fail=engine.old.outcome('score',s['score_id'])
        shared={k:s[k] for k in ('task','query','arm','gen_id','score_id','old_score_id')}
        if output is None:
            rows.extend(dict(**shared,endpoint=e,state=None,reason=None,source_event_ids=[],
                             missing_reason=s['generation_missing_reason'] or fail) for e in ('C','R'))
        else:
            rows.extend(dict(**shared,endpoint=j['endpoint'],state=j['state'],reason=j['reason'],
                             source_event_ids=[s['event_lookup'][x] for x in j['evidence']],missing_reason=None)
                        for j in output['judgments'])
    assert len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==240
    cost=engine.account('score',[(r['arm'],r['score_id']) for r in slots])
    save(RUN/'predictions.json',{'rows':rows})
    save(RUN/'costs.json',cost)
    engine.lock('predictions',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',
                                *engine.old.stage_files('score')])
    print('Paired corrected predictions sealed.',flush=True)


if __name__=='__main__':
    if sys.argv[1]=='prepare':
        prepare()
    elif sys.argv[1]=='run':
        assert os.environ.get('SCALE_JOB_WORK')
        prepare()
        score()
    else:
        raise SystemExit('Expected prepare or run')
