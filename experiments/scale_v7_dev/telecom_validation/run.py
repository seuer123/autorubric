"""Prospective transfer of the frozen five-arm study to dual-control telecom records."""
import argparse
from collections import Counter
import os
from pathlib import Path
import sys
import time

RUN = Path(__file__).resolve().parent
METHOD = RUN.parent / 'contract'
MAT = RUN.parent / 'telecom_pilot'
sys.path.insert(0,str(METHOD))
import study as lib
from study_io import key, load, packed, save, sha

plan=load(RUN/'protocol.json')
arms=plan['arms']
roles=load(MAT/'role_index.json')['tasks']
by_alias={r['task_alias']:r for r in roles}
assert len(roles)==len(by_alias)==12
engine=lib.old
lib.RUN=lib.shared.RUN=engine.RUN=RUN
lib.wk.jdir=lambda _:RUN
lib.ARMS=engine.arms=arms
lib.PLAN={'limits':{'workers':plan['budget']['workers']}}


def source(role,metadata):
    p=(MAT/metadata['path']).resolve()
    if p.parent!=MAT/role or sha(p)!=metadata['sha256']:
        raise ValueError('Material role or hash differs')
    return load(p)


def task_source(role,task):
    if role!='generation':
        raise ValueError('Generation source expected')
    return source(role,by_alias[task]['generation'])


lib.source=task_source


def prepare():
    assert sha(MAT/'materials.lock.json')=='4ea20706110c540e7b820230d553d5d4b6a19dc929bf6919b8d51471b64671ff'
    assert sha(METHOD/'method.lock.json')=='621cb39a3c54c8f04b078f8ff2411b776f98bc75d386a27014040d3f591b6b9f'
    lib.shared.verify(METHOD/'method.lock.json')
    material_lock=load(MAT/'materials.lock.json')
    for rel,digest in material_lock['files'].items():
        assert sha(MAT/rel)==digest
    roots=[RUN/'protocol.json',Path(__file__).resolve(),METHOD/'method.lock.json',MAT/'materials.lock.json',
           MAT/'role_index.json',MAT/'queue.lock.json',METHOD/'study.py',METHOD/'contract.py']
    lib.lock('transfer',roots)
    gen_index={}; selection={}; paths=[]
    for row in roles:
        task=row['task_alias'];data=task_source('generation',task)
        assert data['task_id']==task and 'queries' not in data
        pool=data['support_pool'];by={s['trajectory_id']:s for s in pool}
        assert list(by)==[f'S{i:02}' for i in range(1,5)] and len(packed(pool).encode())<=2000000
        start=time.process_time_ns()
        controls=lib.choose(row['source_task'],pool)
        elapsed=time.process_time_ns()-start
        start=time.process_time_ns()
        chosen=lib.select_pair(data,controls['coverage'])
        extra=time.process_time_ns()-start
        task_at=RUN/'timing'/(task+'.json')
        packets={}; groups={}
        for arm in arms:
            if arm=='scope_only':
                groups[arm]=None
                continue
            pair=controls[arm] if arm in ('random','coverage') else chosen['selected']
            raw=[by[x] for x in pair]
            generic={'instruction':lib.wk.GEN+' '+lib.shared.BASELINE_TEXT,'input':lib.info(data),
                     'support':[engine.frozen.evidence(s,'example_'+str(i))[0] for i,s in enumerate(raw,1)]}
            p=generic
            if arm=='candidate':
                start=time.process_time_ns()
                p=lib.candidate_packet(generic,pair,raw,chosen)
                augment=time.process_time_ns()-start
                assert p['support']==packets['same_pair_direct']['support'] and p['input']==packets['same_pair_direct']['input']
                for contrast in chosen['contrasts']:
                    for side,trace in zip(('left','right'),raw):
                        fact=contrast[side];event=trace['events'][fact['call_index']]
                        receipt=trace['events'][fact['receipt_index']]
                        if event.get('role')!='assistant' or receipt.get('requestor')!='assistant' or receipt.get('matched_call_event')!=event['id']:
                            raise ValueError('Cross-actor or mismatched selected witness')
            packets[arm]=p
            groups[arm]=lib.makejob('gen',p,[])
        if not task_at.exists():
            save(task_at,dict(controls_cpu_ns=elapsed,extra_selection_cpu_ns=extra,index_cpu_ns=augment))
        gen_index[task]=groups
        selection[task]=dict(random=controls['random'],coverage=controls['coverage'],proposal=chosen,
                              pool_bytes=len(packed(pool).encode()),timing=load(task_at))
        paths.extend([MAT/row['generation']['path'],task_at])
    save(RUN/'gen_index.json',gen_index);save(RUN/'selection.json',selection)
    lib.lock('design',[RUN/'transfer.lock.json',RUN/'gen_index.json',RUN/'selection.json',*lib.prepped('gen'),*paths])


def score_inputs():
    lib.verify('generation')
    groups=load(RUN/'rubrics.json');slots=[];hashes={};paths=[]
    for row in roles:
        task=row['task_alias'];spec=lib.info(task_source('generation',task))
        assert len(row['reference'])==2
        for meta in row['reference']:
            q=source('reference',meta);query=meta['blind_query_alias']
            assert q['policy']==spec['policy'] and q['endpoints']==spec['endpoints']
            trace,lookup=engine.frozen.evidence(q['query'],'current')
            master=dict(instruction=lib.wk.JUDGE,input=spec,queries=[trace])
            hashes[task+'|'+query]=key(master);paths.append(MAT/meta['path'])
            for arm,r in groups[task].items():
                s=None
                if r['criteria']:
                    p=dict(instruction=lib.wk.JUDGE,input=spec,rubric=r['criteria'],queries=[trace])
                    assert key({k:v for k,v in p.items() if k!='rubric'})==key(master)
                    s=lib.makejob('score',p,[])
                slots.append(dict(task=task,query=query,arm=arm,gen_id=r['gen_id'],score_id=s,event_lookup=lookup,
                                  generation_missing_reason=r['missing_reason']))
    assert len(slots)==120 and len(hashes)==24
    save(RUN/'score_index.json',slots);save(RUN/'common_query_hashes.json',hashes)
    lib.lock('evaluation_inputs',[RUN/'generation.lock.json',RUN/'score_index.json',RUN/'common_query_hashes.json',
                                  *paths,*lib.prepped('score')])


def score():
    lib.verify('evaluation_inputs');engine.call_all('score',plan['budget']['workers'])
    slots=load(RUN/'score_index.json');rows=[]
    for s in slots:
        result,fail=engine.outcome('score',s['score_id'])
        common={k:s[k] for k in ('task','query','arm','gen_id','score_id')}
        if result:
            for j in result['judgments']:
                rows.append(dict(**common,endpoint=j['endpoint'],state=j['state'],reason=j['reason'],
                                 source_event_ids=[s['event_lookup'][e] for e in j['evidence']],missing_reason=None))
        else:
            rows.extend(dict(**common,endpoint=e,state=None,reason=None,source_event_ids=[],
                             missing_reason=s['generation_missing_reason'] or fail) for e in ('C','R'))
    assert len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==240
    cost={'gen':lib.account('gen',[(a,h) for g in load(RUN/'gen_index.json').values() for a,h in g.items()]),
          'score':lib.account('score',[(s['arm'],s['score_id']) for s in slots]),
          'source_material_lock':sha(MAT/'materials.lock.json')}
    timing=Counter()
    for t in load(RUN/'selection.json').values(): timing.update(t['timing'])
    cost['selection_cpu_ns']=dict(timing)
    save(RUN/'predictions.json',{'rows':rows});save(RUN/'costs.json',cost)
    lib.lock('predictions',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',RUN/'costs.json',*engine.stage_files('score')])


if __name__=='__main__':
    opts=argparse.ArgumentParser();opts.add_argument('stage',choices=['prepare','run']);args=opts.parse_args()
    prepare()
    print('Transfer generation inputs sealed.',flush=True)
    if args.stage=='run':
        if not os.environ.get('SCALE_JOB_WORK'):
            raise ValueError('Isolated job directory required')
        lib.gen();score_inputs();score()
        print('Prospective transfer predictions sealed.',flush=True)
