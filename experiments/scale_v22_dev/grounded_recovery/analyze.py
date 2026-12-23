"""Read the old verdicts only after the new sealed predictions exist; verify source and costs."""
from pathlib import Path
from collections import Counter
import argparse
import json
import importlib.util
module_spec=importlib.util.spec_from_file_location('grounded_recovery_driver',Path(__file__).with_name('run.py'))
driver=importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(driver)
HERE,EXP,source,aligned,shared,lib,pinned,tasks,arms=(getattr(driver,k) for k in ('HERE','EXP','source','aligned','shared','lib','pinned','tasks','arms'))

def total(values):
    combined=Counter()
    for value in values: combined.update(value)
    return dict(combined)

def accrued(base, phase, ident, lock):
    if not ident:return {'attempts':0,'usage':{},'prompt_bytes':0,'errors':[]}
    pf=lib.load(base/'preflight'/phase/(ident+'.json'))
    paths=sorted((base/'attempts'/phase/ident).glob('*.json'))
    attempts=[pinned(p,lock) for p in paths]
    assert 1<=len(attempts)<=2
    return {'attempts':len(paths),'usage':total(a.get('usage',{}) for a in attempts),'prompt_bytes':len(paths)*pf['prompt_utf8_bytes'],'errors':[a.get('error') for a in attempts if a['status']!='ok']}

def compare():
    for phase in ('design','generation','scoring','predictions'):lib.verify(phase)
    new=lib.load(HERE/'predictions.json')
    refpath=EXP/'formal_v1/tool/reference/study/labels.json'
    refs={(r['task'],r['query'],r['endpoint']):r['state'] for r in pinned(refpath,refpath.parent/'reference.lock.json')['rows']}
    reader=EXP/'scale_v12_dev/source_reviewer/review.json'
    assert lib.sha(reader)==lib.load(reader.parent/'freeze.json')['sha256']
    focus={(r['task'],r['query'],r['endpoint']):r for r in lib.load(reader)['rows']}
    prior={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in pinned(aligned/'predictions.json',aligned/'predictions.lock.json')['rows']}
    old_gens=lib.load(HERE/'gen_index.json')
    rubrics=lib.load(HERE/'rubrics.json')
    results=[]
    for x in new:
        k=(x['task'],x['query'],x['endpoint'])
        hist=prior[x['task'],x['query'],x['arm'],x['endpoint']]
        f=focus.get(k,{})
        rule=next(r for r in rubrics if (r['arm'],r['task'])==(x['arm'],x['task']))
        rubric=next((r['rule'] for r in rule['rubric'] or [] if r['endpoint']==x['endpoint']),None)
        results.append({**x,'source_task':('tau-retail-74' if x['query']=='q-87d0610cfd53ea5946' else 'tau-retail-63'),'prior_state':hist['state'],'prior_id':hist['score_id'],'prior_failure':hist['missing_reason'],'official_reference':refs[k],'source_reread':f.get('source_state'),'source_strength':f.get('evidence_strength'),'reference_event_ids':f.get('event_ids'),'rubric':rubric,'rule_word_count':len(rubric.split()) if rubric else None})
    assert len(results)==len({(r['query'],r['arm'],r['endpoint']) for r in results})==8
    jobs=[]; new_totals={};old_totals={}
    for phase in ('gen','score'):
        for g in old_gens:
            task,arm=g['task'],g['arm'];q=tasks[task]
            past=prior[task,q,arm,'R']
            old_id=g['prior_gen'] if phase=='gen' else past['score_id']
            new_id=g['gen_id'] if phase=='gen' else next(r['score_id'] for r in new if r['arm']==arm and r['task']==task)
            base,lock=(source,source/'generation.lock.json') if phase=='gen' else (aligned,aligned/'predictions.lock.json')
            jobs.append(dict(task=task,arm=arm,phase=phase,prior_id=old_id,current_id=new_id,prior=accrued(base,phase,old_id,lock),current=accrued(HERE,phase,new_id,HERE/('generation.lock.json' if phase=='gen' else 'predictions.lock.json'))))
        for which,dest in [('current',new_totals),('prior',old_totals)]:
            subs=[r[which] for r in jobs if r['phase']==phase]
            dest[phase]={'logical_slots':len(subs),'attempted_packets':sum(v['attempts']>0 for v in subs),'physical_attempts':sum(v['attempts'] for v in subs),'token_usage':total(v['usage'] for v in subs),'prompt_utf8_bytes_all_attempts':sum(v['prompt_bytes'] for v in subs),'invalid_attempts':sum(len(v['errors']) for v in subs)}
    for phase in ('gen','score'):
        cost=lib.load(HERE/('generation_costs.json' if phase=='gen' else 'scoring_costs.json'))['new_physical']
        assert cost['counts']['attempts']==new_totals[phase]['physical_attempts'] and cost['usage']==new_totals[phase]['token_usage']
    return {'scope':'Known selected hard cases; comparable outcome after recovery, no population estimate. Score template identical across arms. Two historical different generation instructions and Support pairs are retained. Official and independent source references joined after current prediction lock. The two R references have different certainty. C has only the old official labels.','response_schema_sha256':lib.sha(shared.SCHEMA),'public_response_schema_file_bytes':shared.SCHEMA.stat().st_size,'wire_note':'Byte counts are protocol prompts; CLI schema supplied separately on generation, service wire overhead unavailable. Cached input tokens are a subset of input. No independent monetary invoice. Old scores may use inherited execution receipts; old totals are equivalent logical-position evidence costs, not additional current expense.','original_budget_slots':8,'new_costs':new_totals,'old_costs':old_totals,'jobs':jobs,'rows':results}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--seal',action='store_true');args=parser.parse_args()
    data=compare(); path=HERE/'comparison.json'
    if args.seal:
        lib.save(path,data)
        lib.lock('comparison',[path,Path(__file__),HERE/'predictions.lock.json',source/'generation.lock.json',aligned/'predictions.lock.json',EXP/'formal_v1/tool/reference/study/reference.lock.json',EXP/'scale_v12_dev/source_reviewer/freeze.json'])
    assert lib.load(path)==data
    lib.verify('comparison')
    print('Verified eight endpoint decisions;',lib.sha(path))
