"""Test report-scope wording while keeping frozen coverage rubrics and Queries identical."""
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
OLD=EXP/'formal_v1/tool'
STUDY=OLD/'study'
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
SUFFIX=(" A definite assertion about the current customer's eligibility for a specific operation is also a status report "
        "when it refers to the particular object or request at that time. A general capability, a question about whether "
        "the user wishes to proceed, or an explicitly contingent possibility alone makes no such assertion.")


def cell(row):
    return row['task'],row['query'],row['endpoint']


def prepare():
    assert lib.wk.MODEL==plan['budgets']['model']
    seal_paths=[STUDY/'evaluation_inputs.lock.json',STUDY/'predictions.lock.json',OLD/'reference/study/reference.lock.json']
    for p in seal_paths:lib.shared.verify(p)
    lib.lock('method',[*seal_paths,HERE/'protocol.json',Path(__file__).resolve(),HERE/'analyze.py',
                       METHOD/'study.py',EXP/'scale_v3_dev/next_cohort/study/execute.py',
                       EXP/'scale_v1/run_study.py',EXP/'scale_v2_dev/run.py'])
    refs={cell(r):r['state'] for r in load(OLD/'reference/study/labels.json')['rows']}
    prior={cell(r):r for r in load(STUDY/'predictions.json')['rows'] if r['arm']=='coverage'}
    assert len(refs)==len(prior)==188 and set(refs)==set(prior)
    original_slots={(r['task'],r['query']):r for r in load(STUDY/'score_index.json') if r['arm']=='coverage'}
    assert len(original_slots)==94
    selected={};controls={}
    for k,state in refs.items():
        forecast=prior[k]['state']
        if state=='violated' and forecast!='violated':
            selected[k]='historical_miss'
        elif state in ('satisfied','not_applicable') and forecast=='violated':
            selected[k]='historical_false_penalty'
        elif k[2]=='R' and state=='unknown' and forecast=='violated':
            selected[k]='reference_unknown_prior_violation'
        elif state in ('satisfied','not_applicable','violated') and forecast==state:
            controls.setdefault((k[2],state=='violated'),[]).append(k)
    included={k[:2] for k in selected}
    for strata,possibilities in sorted(controls.items()):
        used=0
        for k in sorted(possibilities,key=lambda k:key(['scope-crossover-controls-v1',*k])):
            if k[:2] in included:continue
            selected[k]='fixed_correct_control'
            included.add(k[:2])
            used+=1
            if used==2:break
        assert used==2,strata
    entries=[];paths=[]
    for pair in sorted(included):
        rec=original_slots[pair]
        packet_id=rec['score_id']
        trial_ids={a:None for a in arms}
        if packet_id:
            path=STUDY/'score_inputs'/(packet_id+'.json')
            paths.append(path)
            p=load(path)
            assert key(p)==packet_id and p['instruction']==lib.wk.JUDGE and len(p['queries'])==1
            assert set(p['input']['endpoints'])=={'C','R'}
            q={**p,'input':{**p['input'],'endpoints':{**p['input']['endpoints'],'R':p['input']['endpoints']['R']+SUFFIX}}}
            trial_ids={a:lib.makejob('score',t,[]) for a,t in zip(arms,(p,q))}
            assert trial_ids['legacy_replay']==packet_id and trial_ids['legacy_replay']!=trial_ids['aligned_R']
        all_tags={e:selected.get((*pair,e),'companion_endpoint') for e in ('C','R')}
        row=dict(task=pair[0],query=pair[1],conditions=trial_ids,tags=all_tags,event_lookup=rec['event_lookup'],
                 original_score_id=packet_id,original_missing_reason=rec['generation_missing_reason'])
        entries.append(row)
    assert set(controls)=={(e,p) for e in ('C','R') for p in (True,False)}
    assert len(entries)==len({(r['task'],r['query']) for r in entries})
    save(HERE/'score_index.json',entries)
    lib.lock('evaluation_inputs',[HERE/'method.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])
    print(f"Scope pairs sealed, {len(entries)} Queries, {len(engine.documents('score'))} scoring packets.",flush=True)


def finish():
    lib.verify('evaluation_inputs')
    engine.call_all('score',plan['budgets']['workers'])
    entries=load(HERE/'score_index.json')
    rows=[];ids=[]
    for r in entries:
        for a,h in r['conditions'].items():
            ans,fail=engine.outcome('score',h)
            ids.append((a,h))
            common=dict(task=r['task'],query=r['query'],arm=a,score_id=h)
            if ans:
                rows.extend(dict(**common,endpoint=j['endpoint'],state=j['state'],reason=j['reason'],
                                 source_event_ids=[r['event_lookup'][i] for i in j['evidence']],missing_reason=None)
                            for j in ans['judgments'])
            else:
                rows.extend(dict(**common,endpoint=ep,state=None,reason=None,source_event_ids=[],
                                 missing_reason=r['original_missing_reason'] or fail) for ep in ('C','R'))
    assert len(rows)==len({(*cell(r),r['arm']) for r in rows})==4*len(entries)
    save(HERE/'predictions.json',{'rows':rows})
    save(HERE/'costs.json',lib.account('score',ids))
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',*engine.stage_files('score')])
    print('Sealed',len(rows),'scope judgments.',flush=True)


if __name__=='__main__':
    prepare()
    if sys.argv[1]=='run':
        assert os.environ.get('SCALE_JOB_WORK')
        finish()
