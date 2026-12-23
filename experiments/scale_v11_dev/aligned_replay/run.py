"""Re-score every original frozen rubric with the same corrected report scope."""
import ast
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
PREV=TOOL/'study'
V10=EXP/'scale_v10_dev'
METHOD=EXP/'scale_v7_dev/contract'
sys.path.insert(0,str(METHOD))
import study as lib
from study_io import key,load,save,sha

engine=lib.old
lib.RUN=lib.shared.RUN=engine.RUN=HERE
lib.wk.jdir=lambda _:HERE
plan=load(HERE/'protocol.json')
arms=plan['arms']
lib.ARMS=engine.arms=arms


def added_scope():
    old=ast.parse((V10/'scope_crossover/run.py').read_text())
    matches=[node.value for node in old.body if isinstance(node,ast.Assign)
             and any(isinstance(dst,ast.Name) and dst.id=='SUFFIX' for dst in node.targets)]
    assert len(matches)==1
    return ast.literal_eval(matches[0])


def previous_receipts():
    roots=[V10/'scope_crossover',V10/'pool_comparison']
    histories={}
    locks=[]
    for root in roots:
        files={}
        for n in ('evaluation_inputs','predictions'):
            path=root/(n+'.lock.json')
            lib.shared.verify(path)
            locks.append(path)
            files.update(load(path)['files'])
        for p in (root/'score_outputs').glob('*.json'):
            trace=load(p)
            assert trace['packet_sha256']==p.stem and trace['model_requested']==lib.wk.MODEL and not trace['tool_events']
            histories.setdefault(p.stem,(root,files))
    return histories,locks


def prepare():
    assert lib.wk.MODEL==plan['cost']['model']
    locks=[PREV/(n+'.lock.json') for n in ('design','generation','evaluation_inputs','predictions')]
    locks.append(TOOL/'reference/study/reference.lock.json')
    for lock in locks:
        lib.shared.verify(lock)
    original=load(PREV/'score_index.json')
    assert len(original)==376 and len({(r['task'],r['query']) for r in original})==94
    assert set(r['arm'] for r in original)==set(arms)
    histories,prior_locks=previous_receipts()
    dependencies=[*locks,*prior_locks,HERE/'protocol.json',HERE/'analyze.py',Path(__file__).resolve(),
                  V10/'scope_crossover/run.py',METHOD/'study.py',EXP/'scale_v1/run_study.py',
                  EXP/'scale_v2_dev/run.py',EXP/'scale_v3_dev/next_cohort/study/execute.py']
    lib.lock('method',dependencies)
    suffix=added_scope()
    rows=[];paths=[]
    for r in original:
        h=r['score_id']
        aligned=None
        if h:
            source=PREV/'score_inputs'/(h+'.json')
            paths.append(source)
            old=load(source)
            assert h==key(old) and old['instruction']==lib.wk.JUDGE and len(old['queries'])==1
            spec=old['input'];endpoints=spec['endpoints']
            assert set(endpoints)=={'C','R'} and suffix not in endpoints['R']
            packet={**old,'input':{**spec,'endpoints':{**endpoints,'R':endpoints['R']+suffix}}}
            new_id=key(packet)
            aligned=lib.makejob('score',packet,[histories[new_id]] if new_id in histories else [])
        rows.append({**r,'old_score_id':h,'score_id':aligned})
    assert len({(r['task'],r['query'],r['arm']) for r in rows})==376
    save(HERE/'score_index.json',rows)
    lib.lock('evaluation_inputs',[HERE/'method.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])
    print('Frozen 376 arm/Query slots and',len(engine.documents('score')),'different score packets.',flush=True)


def finish():
    lib.verify('evaluation_inputs')
    engine.call_all('score',plan['cost']['workers'])
    slots=load(HERE/'score_index.json')
    rows=[]
    for r in slots:
        x,fail=engine.outcome('score',r['score_id'])
        common={k:r[k] for k in ('task','query','arm','gen_id','score_id','old_score_id')}
        if x:
            rows.extend(dict(**common,endpoint=j['endpoint'],state=j['state'],reason=j['reason'],
                             source_event_ids=[r['event_lookup'][i] for i in j['evidence']],missing_reason=None)
                        for j in x['judgments'])
        else:
            rows.extend(dict(**common,endpoint=ep,state=None,reason=None,source_event_ids=[],
                             missing_reason=r['generation_missing_reason'] or fail) for ep in ('C','R'))
    assert len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==752
    save(HERE/'predictions.json',{'rows':rows})
    costs=lib.account('score',[(r['arm'],r['score_id']) for r in slots])
    costs['generation_new']=0
    costs['historical_cost_path']=str((PREV/'costs.json').relative_to(REPO))
    costs['historical_cost_sha256']=sha(PREV/'costs.json')
    save(HERE/'costs.json',costs)
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',
                            *engine.stage_files('score')])
    print('Sealed all 752 endpoint positions.',flush=True)


if __name__=='__main__':
    prepare()
    if sys.argv[1]=='run':
        assert os.environ.get('SCALE_JOB_WORK')
        finish()
