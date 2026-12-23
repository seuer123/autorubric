"""Run five aligned-scope arms on fixed, previously used development material."""
from collections import Counter
import importlib.util
import os
from pathlib import Path
import sys
import time

from schema import compile_rules, proposal, specification

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
METHOD=EXP/'scale_v7_dev/contract'
SELECTOR=HERE.parent/'policy_selector'
OLDER=HERE.parent/'conditional'
MAT=EXP/'scale_v3_dev/next_cohort'
sys.path[:0]=[str(METHOD),str(EXP/'formal_v1/tool/reference')]
import study as lib
from study_io import key,load,packed,save,sha
from intake import parse

module=importlib.util.spec_from_file_location('frozen_policy_selector', SELECTOR/'selector.py')
contrast=importlib.util.module_from_spec(module)
module.loader.exec_module(contrast)
lib.RUN=lib.shared.RUN=lib.old.RUN=HERE
lib.wk.jdir=lambda _:HERE
plan=load(HERE/'protocol.json')
arms=plan['arms']
lib.ARMS=lib.old.arms=arms
engine=lib.old
prior_read=lib.orig_check


def checked(raw,phase,inp):
    if phase=='gen' and 'rule_schema' in inp:
        return compile_rules(inp,parse(raw))
    return prior_read(raw,phase,inp)


lib.wk.checked_obj=lib.shared.checked=checked


def take(path):
    p=(MAT/path).resolve()
    assert sha(p)==load(MAT/'materials.lock.json')['files'][path]
    return load(p)


def interrupted_trial():
    """Bind every durable request receipt and carry exact validated generic requests forward."""
    design=OLDER/'design.lock.json'
    lib.shared.verify(design)
    history=load(design)['files']
    attempt_files=sorted((OLDER/'attempts/gen').glob('*/*.json'))
    outputs=sorted((OLDER/'gen_outputs').glob('*.json'))
    assert not (OLDER/'generation.lock.json').is_file()
    assert not (OLDER/'predictions.json').is_file()
    artifacts=[design,OLDER/'run.log',*attempt_files,*outputs]
    lib.lock('interrupted_trial',artifacts)
    successful=set()
    total=Counter();usage=Counter()
    for p in attempt_files:
        receipt=load(p)
        packet=load(OLDER/'gen_inputs'/(p.parent.name+'.json'))
        k='structured' if 'rule_schema' in packet else 'generic'
        total[k+'_attempts']+=1
        total[k+'_without_usage']+=int(not receipt.get('usage'))
        total[k+'_failed']+=int(receipt['status']!='ok')
        usage.update(receipt.get('usage',{}))
    for p in outputs:
        k=p.stem
        inp=OLDER/'gen_inputs'/(k+'.json')
        old=load(p)
        packet=load(inp)
        if 'rule_schema' in packet:
            continue
        assert old['packet_sha256']==k==key(packet) and old['model_requested']==lib.wk.MODEL
        assert prior_read(old['raw'],'gen',packet)==old['output'] and not old['tool_events']
        assert any(f.parent.name==k for f in attempt_files)
        successful.add(k)
    history.update({str(p.relative_to(REPO)):sha(p) for p in artifacts})
    save(HERE/'interrupted_cost.json',dict(durable_counts=dict(total),usage=dict(usage),work_completed='generation only',
          reusable_generic=len(successful),worker_limit=5,
          accounting_limit='The stop may have interrupted in-flight requests before writing durable receipts. Their usage is unknown. Exact reused requests are separately identified to avoid double counting.'))
    return history,successful


def prepare():
    assert lib.wk.MODEL==plan['budgets']['model']
    selection_lock=SELECTOR/'mechanism.lock.json'
    assert sha(selection_lock)=='6fdbd1893f67a3ba520017fe593e1dcc5b5eb81a35854c7c0d0432d16b862bfd'
    selection_inputs=[]
    for name,digest in load(selection_lock)['files'].items():
        p=SELECTOR/name
        assert sha(p)==digest
        selection_inputs.append(p)
    deps=[HERE/'protocol.json',HERE/'schema.py',Path(__file__).resolve(),METHOD/'study.py',METHOD/'method.lock.json',
          selection_lock,*selection_inputs,MAT/'materials.lock.json',MAT/'split.lock.json',
          EXP/'scale_v1/run_study.py',EXP/'scale_v1/select_pairs.py',EXP/'scale_v3_dev/fresh/method.py',
          EXP/'scale_v2_dev/run.py',MAT/'study/execute.py']
    deps.extend([HERE/'analyze.py',HERE/'test_schema.py',HERE/'audit_format.py',HERE/'format_regression.json',
                 EXP/'formal_v1/tool/reference/intake.py'])
    history,successful=interrupted_trial()
    deps.extend([HERE/'interrupted_trial.lock.json',HERE/'interrupted_cost.json'])
    lib.lock('proposal',deps)
    tasks=[r['task_id'] for r in load(MAT/'split.lock.json')['selection']]
    assert len(set(tasks))==len(tasks)==18
    index={};selection={};paths=[]
    for task in tasks:
        src='generation/'+task+'.json'
        data=take(src)
        pool=data['support_pool']
        by_id={r['trajectory_id']:r for r in pool}
        assert len(pool)==len(by_id)==8 and 'queries' not in data
        size=len(packed(pool).encode())
        assert size<=plan['budgets']['pool_bytes']
        start=time.process_time_ns()
        common=lib.choose(task,pool)
        select_base=time.process_time_ns()-start
        start=time.process_time_ns()
        picked=contrast.select_pair(data,common['coverage'])
        selected=picked['selected']
        select_new=time.process_time_ns()-start
        timing=HERE/'timing'/(task+'.json')
        if not timing.exists():
            save(timing,dict(controls_cpu_ns=select_base,additional_candidate_cpu_ns=select_new))
        paths.extend([timing,MAT/src])
        selection[task]=dict(coverage=common['coverage'],random=common['random'],selected=selected,
                             proposal=picked,pool_bytes=size,timing=load(timing))
        groups={}
        for a in arms:
            base=common['random'] if a=='random' else common['coverage'] if a in ('coverage','coverage_structured') else selected
            examples=[engine.frozen.evidence(by_id[i],'example_'+str(j))[0] for j,i in enumerate(base,1)]
            generic=dict(instruction=lib.wk.GEN+' '+lib.shared.BASELINE_TEXT,input=specification(data),support=examples)
            packet=proposal(generic,lib.wk.POLICY) if a in ('candidate','coverage_structured') else generic
            reuse=[(OLDER,history)] if key(packet) in successful else []
            groups[a]=lib.makejob('gen',packet,reuse)
        index[task]=groups
    save(HERE/'selection.json',selection);save(HERE/'gen_index.json',index)
    lib.lock('design',[HERE/'proposal.lock.json',HERE/'selection.json',HERE/'gen_index.json',*paths,*lib.prepped('gen')])
    print('Generation inputs sealed:',len(engine.documents('gen')),flush=True)


def generate():
    lib.verify('design')
    engine.call_all('gen',plan['budgets']['workers'])
    rubrics={}
    for t,gr in load(HERE/'gen_index.json').items():
        rubrics[t]={}
        for a,h in gr.items():
            ans,reason=engine.outcome('gen',h)
            rubrics[t][a]=dict(gen_id=h,criteria=ans['criteria'] if ans else None,
                               provenance=ans.get('provenance') if ans else None,missing_reason=reason)
    save(HERE/'rubrics.json',rubrics)
    lib.lock('generation',[HERE/'design.lock.json',HERE/'rubrics.json',*engine.stage_files('gen')])


def evaluation_inputs():
    lib.verify('generation')
    rows=[];paths=[]
    for task,m in load(HERE/'rubrics.json').items():
        p='scoring/'+task+'.json'
        source=take(p)
        assert len(source['queries'])==2
        paths.append(MAT/p)
        for q in source['queries']:
            instance,lookup=engine.frozen.evidence(q,'current')
            common=dict(instruction=lib.wk.JUDGE,input=specification(source),queries=[instance])
            for a,r in m.items():
                score_id=lib.makejob('score',{**common,'rubric':r['criteria']},[]) if r['criteria'] else None
                rows.append(dict(task=task,query=q['trajectory_id'],arm=a,score_id=score_id,gen_id=r['gen_id'],
                                 lookup=lookup,common_packet_sha256=key(common),generation_missing_reason=r['missing_reason']))
    assert len(rows)==180 and len({r['common_packet_sha256'] for r in rows})==36
    save(HERE/'score_index.json',rows)
    lib.lock('evaluation_inputs',[HERE/'generation.lock.json',HERE/'score_index.json',*paths,*lib.prepped('score')])


def score():
    lib.verify('evaluation_inputs')
    engine.call_all('score',plan['budgets']['workers'])
    rows=[];slots=load(HERE/'score_index.json')
    for s in slots:
        ans,failure=engine.outcome('score',s['score_id'])
        base={k:s[k] for k in ('task','query','arm','score_id','gen_id')}
        if ans:
            rows.extend({**base,'endpoint':r['endpoint'],'state':r['state'],'reason':r['reason'],
                         'source_event_ids':[s['lookup'][x] for x in r['evidence']],'missing_reason':None}
                        for r in ans['judgments'])
        else:
            rows.extend({**base,'endpoint':ep,'state':None,'reason':None,'source_event_ids':[],
                         'missing_reason':s['generation_missing_reason'] or failure} for ep in ('C','R'))
    assert len(rows)==len({(r['task'],r['query'],r['arm'],r['endpoint']) for r in rows})==360
    save(HERE/'predictions.json',{'rows':rows})
    g=[(a,h) for r in load(HERE/'gen_index.json').values() for a,h in r.items()]
    cost={'gen':lib.account('gen',g),'score':lib.account('score',[(s['arm'],s['score_id']) for s in slots])}
    timings=Counter()
    for r in load(HERE/'selection.json').values():
        timings.update(r['timing'])
    cost['selector_cpu_ns']=dict(timings)
    save(HERE/'costs.json',cost)
    lib.lock('predictions',[HERE/'evaluation_inputs.lock.json',HERE/'predictions.json',HERE/'costs.json',
                            *engine.stage_files('score')])
    print('Predictions sealed:',len(rows),flush=True)


if __name__=='__main__':
    prepare()
    if sys.argv[1]=='run':
        assert os.environ.get('SCALE_JOB_WORK')
        generate();evaluation_inputs();score()
