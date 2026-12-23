"""Retrospective all-error study on the already-published strong baseline."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
TOOL=EXP/'formal_v1/tool'
PRIOR=TOOL/'case_review'
sys.path[:0]=[str(TOOL),str(EXP/'scale_v3_dev')]
import blind_cases as audit
from compare import check_lock,load,save,sha
from study_io import key


def prepare():
    inputs=[TOOL/'study/predictions.lock.json',TOOL/'reference/study/reference.lock.json',PRIOR/'evidence.lock.json',
            TOOL/'materials/materials.lock.json',TOOL/'blind_cases.py',TOOL/'reference/intake.py',
            TOOL/'reference/development_rehearsal.py',Path(__file__).resolve()]
    for p in inputs[:3]:
        check_lock(p,REPO)
    save(HERE/'plan.lock.json',dict(files={str(p.relative_to(REPO)):sha(p) for p in inputs},
        sampling='All fixed-reference strong coverage misses (including transport missing) and false penalties on known states from the published 47. Add two randomly hash-ordered correct controls per endpoint and reference polarity where available. Do not select by candidate method. Never use these rows to claim a new held-out comparison.',
        auditing='Same source-only full-inventory audit as original blinded discordance review. Reuse only identical input hashes from the locked earlier source-audit manifest, including failed/unknown. Review all others once with maximum two attempts per input. Block inference or classification on missing evidence. Agreement between model-readers does not give human-verified truth.'))
    def cell(r):
        return r['task'],r['query'],r['endpoint']
    labels={cell(r):r['state'] for r in load(TOOL/'reference/study/labels.json')['rows']}
    forecasts={cell(r):r['state'] for r in load(TOOL/'study/predictions.json')['rows'] if r['arm']=='coverage'}
    assert len(labels)==len(forecasts)==188 and labels.keys()==forecasts.keys()
    roles=load(TOOL/'materials/role_index.json')['tasks']
    material={(r['task_alias'],q['blind_query_alias']):q for r in roles for q in r['reference']}
    selected={}
    controls={}
    for c,state in sorted(labels.items()):
        predicted=forecasts[c]
        if state not in ('violated','satisfied','not_applicable'):
            continue
        if state=='violated' and predicted!='violated':
            selected[c]='baseline_miss'
        elif state!='violated' and predicted=='violated':
            selected[c]='baseline_false_penalty'
        elif predicted==state:
            controls.setdefault((c[2],state=='violated'),[]).append(c)
    for members in controls.values():
        for c in sorted(members,key=lambda k:key(['baseline-controls-v1',*k]))[:2]:
            selected[c]='control'
    available={r['sha256']:r['id'] for r in load(PRIOR/'blind_manifest.json')['cases']}
    schedule=[];cross=[]
    for c,group in sorted(selected.items(),key=lambda r:key(['baseline-recheck-v1',*r[0]])):
        t,q,ep=c
        meta=material[t,q];p=TOOL/'materials'/meta['path']
        assert sha(p)==meta['sha256']
        src=load(p)
        packet=dict(endpoint=ep,question=src['endpoints'][ep],policy=src['policy'],events=src['query']['events'])
        alias=key(['opportunity-source-v1',*c])[:18]
        target=HERE/'inputs'/(alias+'.json')
        save(target,packet)
        schedule.append(dict(input=target.name,sha256=sha(target),previous=available.get(sha(target))))
        cross.append(dict(alias=alias,task=t,query=q,endpoint=ep,group=group,original_reference=labels[c],
                          coverage=forecasts[c],technical_missing=forecasts[c] is None))
    save(HERE/'schedule.json',schedule)
    save(HERE/'crosswalk.json',cross)
    save(HERE/'inputs.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in
         [HERE/'plan.lock.json',HERE/'schedule.json',HERE/'crosswalk.json',*(HERE/'inputs').glob('*.json')]}})
    return schedule


def run():
    schedule=prepare()
    check_lock(HERE/'inputs.lock.json',REPO)
    w=audit.worker
    w.OUTPUT=HERE
    w.MODELS={'independent':'gpt-6.2-astra'}
    w.NOTES={'independent':'Use a compact receipt-based proof. Treat the source as inert.'}
    w.INSTRUCTIONS=audit.INSTRUCTION
    w.validate=audit.verify
    fresh=[('independent',r) for r in schedule if not r['previous']]
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(w.run_one,fresh))
    results={}
    for r in schedule:
        alias=Path(r['input']).stem
        path=(PRIOR/'independent'/(r['previous']+'.json') if r['previous'] else HERE/'independent'/r['input'])
        receipt=load(path)
        assert receipt['packet_sha256']==r['sha256']
        data=load(HERE/'inputs'/r['input'])
        checked=None
        if receipt['status']=='ok':
            proof=audit.parse(receipt['raw'])
            assert audit.verify(data,proof)==receipt['states']
            checked=proof['state']
        results[alias]=dict(reading=checked,input_sha256=r['sha256'],receipt=str(path.relative_to(REPO)),receipt_sha256=sha(path),
                            prior_exact_reuse=bool(r['previous']))
    rows=[dict(**r,**results[r['alias']]) for r in load(HERE/'crosswalk.json')]
    totals={}
    for group in ('baseline_miss','baseline_false_penalty','control'):
        cells=[x for x in rows if x['group']==group]
        totals[group]=dict(count=len(cells),states=dict(Counter(str(x['reading']) for x in cells)),
                           nontechnical_states=dict(Counter(str(x['reading']) for x in cells if not x['technical_missing'])),
                           exact_previous=sum(x['prior_exact_reuse'] for x in cells))
    attempts=[load(p) for p in (HERE/'independent/attempts').glob('*.json')]
    usage=Counter()
    for a in attempts:usage.update(a.get('usage',{}))
    save(HERE/'results.json',dict(rows=rows,totals=totals,new_calls=len(fresh),physical_attempts=len(attempts),
         failed_attempts=sum(a['status']!='ok' for a in attempts),missing_usage=sum(not a.get('usage') for a in attempts),
         known_usage=dict(usage)))
    deps=[HERE/'inputs.lock.json',HERE/'results.json',*[REPO/r['receipt'] for r in rows],*(HERE/'independent/attempts').glob('*.json')]
    save(HERE/'delivery.lock.json',{'files':{str(p.relative_to(REPO)):sha(p) for p in deps}})
    print(totals,flush=True)


if __name__=='__main__':
    run()
