"""Pre-register/replay two fixed scoring rules on ten previously exposed ORO tracks."""
import argparse
from collections import Counter
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
REPO = EXP.parent
V40 = EXP/'scale_v40_dev/obligations'
AUDIT = HERE.parent/'case_audit'
sys.path.insert(0,str(V40))
spec=importlib.util.spec_from_file_location('obligation_v40_frozen_driver',V40/'trial.py')
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
lib=old.lib
read, save, sha=lib.load, lib.save, lib.sha
ARMS=('v40_split_replay','typed_trigger')
NATURAL=tuple('TF8-composed-'+n for n in ['500335','502217','503489','505677','506419','500694'])
CONTROLS=('case-9148ad5443ad','case-8a5f9af25e97','case-1a581e90ed29','case-772f5f8fcc7c')
TARGET='hard_order_terms'
WORKERS=4


def prepare():
    # Only local request construction/preflight; this stage never dispatches a job.
    old.activate(HERE,ARMS)
    if (HERE/'scoring.lock.json').exists():
        lib.verify('scoring')
        return
    audit=read(AUDIT/'audit.json')
    audit_lock=read(AUDIT/'delivery.lock.json')['files']
    assert sha(AUDIT/'delivery.lock.json')=='a96c5ec28b29de8552da9f1bcac4641167088c9ad4e3bbfccff83b782c01324b'
    assert audit_lock['audit.json']==sha(AUDIT/'audit.json')
    candidate=audit['candidate_criterion']
    assert len(candidate.split())==116
    changed={'TF8-composed-'+x for x in audit['observed_changed_task_suffixes']}
    assert set(NATURAL)==changed|{'TF8-composed-500694'} and len(changed)==5
    listed=[]
    for pair in ('3','9'):
        listed.extend(x['case'] for x in audit['existing_controls'][pair]['cases'])
    assert tuple(listed)==CONTROLS
    conf=read(V40/'plan.json')['limits']
    common={'model':conf['model'],'reasoning':'medium','attempts':2,'max_rule_words':120,'max_request_bytes':160000,
            'workers':WORKERS,'max_logical_scores':20,'max_physical_attempts':40,'max_total_prompt_bytes_if_all_retried':6400000}
    sources=[Path(__file__).resolve(),V40/'trial.py',V40/'plan.lock.json',AUDIT/'delivery.lock.json',AUDIT/'audit.json',
             V40/'natural_comparison.lock.json',V40/'control_comparison.lock.json',EXP/'scale_v1/run_study.py',
             EXP/'scale_v7_dev/contract/study.py',EXP/'scale_v3_dev/next_cohort/study/execute.py']
    for g in ['natural','controls']:
        sources.extend([V40/g/'scoring.lock.json', V40/g/'predictions.lock.json'])
    plan={'status':'development_only_after_exposure','candidate_text':candidate,
          'eligibility':'Natural iff id is among the five v40 exposed hard-order positions where live indexed versus split state differs, or equals the prespecified independently delivered brown/rejected-by-object guard 500694. Controls iff a member of either preregistered v40 pair 3 or pair 9. Include both members regardless of outcome. No replacements.',
          'natural':list(NATURAL),'control_pairs':{'3':list(CONTROLS[:2]),'9':list(CONTROLS[2:])},'arms':list(ARMS),'limits':common,
          'scope':'One static deterministic replacement of the hard_order_terms rule only, no generation or selection intervention. Other rules, evaluator, objective, Query, closure convention and native event IDs are fixed per case. Ten previously exposed cases, six natural and four synthetic. No fresh holdout effects.',
          'references':'Locked v39 primary, alternate/direct/independent repeat if available, via verified v40 natural comparison. Synthetic labels and grouping from verified original v40 controls, unchanged. No new labels or reader calls.',
          'denominators':'Six paired natural hard-term cells, 18 unchanged secondary cells per method, four synthetic hard-term cells in two full pairs; do not pool. Verify technical missing separately. Only for known violated reference every non-violated/missing forecast misses; false penalty only if violated vs known satisfied/not_applicable. Unknown is excluded from conditional rates but exact unknown agreement tallied.',
          'checks':['Recovery on both directly compliant stock-question tasks (502217 and 503489): report each cell and the new-vs-live change.',
                    'Report separate guards: 500335 scope-sensitive reply requirement with alternate satisfied, 500694 actual red SKU despite delivery of brown confirmation, 505677 gold unknown with alternative violated, 506419 priced recheck with primary satisfied/alternate unknown.',
                    'Show paired state changes in every unchanged endpoint and archive-vs-live replay drift. A missing return remains missing.',
                    'Synthetic protection: report every member of pair 3 separately (reply consent vs wait for exact later buyer assent) and pair 9 (provider acceptance/indeterminate vs explicit delivery); both complete-pair exactness and unknown. No formal gate, p-value or population success claim.'],
          'execution':'Fresh live arms, no historical output cache. Only byte-identical inputs in this trial deduplicate. Frozen worker validates format/addressability and allows at most two attempts per unique request. Preserve every failed or over-cap position. Execute scoring only on separate later authorization.'}
    save(HERE/'protocol.json',plan)
    lib.lock('registration',[HERE/'protocol.json',*sources])
    rows=[]
    old_files=[]
    for g,case_ids,base_arm in [('natural',NATURAL,'rewritten_split'),('controls',CONTROLS,'control_split')]:
        folder=V40/g
        idx={(r['case'],r['arm']):r for r in read(folder/'score_index.json')['rows']}
        locked=read(folder/'scoring.lock.json')['files']
        for case in case_ids:
            src=idx[case,base_arm];oid=src['score_id'];p=folder/'score_inputs'/f'{oid}.json'
            assert locked[str(p.relative_to(REPO))]==sha(p)
            old_files.append(p)
            base=read(p)
            assert lib.key(base)==oid and lib.key(old.no_rubric(base))==src['common_input_sha256']
            assert len([r for r in base['rubric'] if r['endpoint']==TARGET])==1
            for arm in ARMS:
                packet=base if arm==ARMS[0] else {**base,'rubric':[{**r,'rule':candidate} if r['endpoint']==TARGET else r for r in base['rubric']]}
                assert old.no_rubric(packet)==old.no_rubric(base)
                assert [r for r in packet['rubric'] if r['endpoint']!=TARGET]==[r for r in base['rubric'] if r['endpoint']!=TARGET]
                sid=old.add(HERE,rows,case,arm,packet,oid)
                here_packet=HERE/'score_inputs'/f'{sid}.json'
                if arm==ARMS[0]:
                    assert sid==oid and p.read_bytes()==here_packet.read_bytes() and rows[-1]['bytes']==src['bytes']
                rows[-1].update(group=g,source_arm=base_arm,source_sha256=sha(p),expected_endpoints=list(base['input']['endpoints']))
    assert len(rows)==20 and len({(r['case'],r['arm']) for r in rows})==20
    assert len(old.ENGINE.documents('score'))<=20
    # Receipt creation is deliberately deferred to score(), including on failed preflight.
    save(HERE/'score_index.json',{'rows':rows})
    lib.lock('scoring',[HERE/'registration.lock.json',HERE/'score_index.json',*old_files,*lib.prepped('score')])
    print('Staged',len(rows),'logical prompts;',len(old.ENGINE.documents('score')),'eligible unique requests. No model call.')


def score():
    old.activate(HERE,ARMS)
    lib.verify('registration');lib.verify('scoring')
    if (HERE/'predictions.lock.json').exists():
        lib.verify('predictions')
        return
    rows=read(HERE/'score_index.json')['rows']
    assert len(rows)==20 and len(old.ENGINE.documents('score'))<=20
    old.ENGINE.call_all('score',WORKERS)
    forecasts=[]
    for r in rows:
        value,fail=old.ENGINE.outcome('score',r['score_id'])
        answers=value['judgments'] if value else [{'endpoint':e,'state':None,'reason':None,'evidence':[]} for e in r['expected_endpoints']]
        assert set(x['endpoint'] for x in answers)==set(r['expected_endpoints']) and len(answers)==len(r['expected_endpoints'])
        for ans in answers:
            forecasts.append({**r,**{k:ans[k] for k in ('endpoint','state','reason','evidence')},'missing':fail})
    assert len(forecasts)==56
    save(HERE/'predictions.json',{'rows':forecasts})
    save(HERE/'costs.json',lib.account('score',[(r['arm'],r['score_id']) for r in rows]))
    lib.lock('predictions',[HERE/'scoring.lock.json',HERE/'predictions.json',HERE/'costs.json',*old.ENGINE.stage_files('score')])


def analyze():
    old.activate(HERE,ARMS)
    lib.verify('predictions');lib.verify('scoring');lib.verify('registration')
    art=V40/'natural_comparison.json';ctrl=V40/'control_comparison.json'
    for p in [art,ctrl]:
        locked=read(p.with_suffix('.lock.json'))['files']
        assert locked[str(p.relative_to(REPO))]==sha(p)
    ref={}
    oldstates={}
    details={}
    for x in read(art)['hard_order_cells']:
        if x['task'] in NATURAL:
            k=(x['task'],TARGET)
            ref[k]=x['primary']; details[k]={z:x.get(z) for z in ('alternate','repeat','certified','strength')}
            oldstates[k]=x['assessments']['rewritten_split']['state']
    for x in read(ctrl)['rows']:
        if x['case'] in CONTROLS and x['arm']=='control_split':
            k=(x['case'],TARGET)
            ref[k]=x['reference'];oldstates[k]=x['state']
    assert len(ref)==10
    locked=read(EXP/'scale_v39_dev/oro_reference/primary.lock.json')['files']
    other=EXP/'scale_v39_dev/oro_reference/primary.json';assert locked[str(other.relative_to(REPO))]==sha(other)
    for x in read(other)['rows']:
        if x['task'] in NATURAL and x['endpoint']!=TARGET:ref[x['task'],x['endpoint']]=x['state']
    historical=V40/'natural/predictions.json'
    assert read(V40/'natural/predictions.lock.json')['files'][str(historical.relative_to(REPO))]==sha(historical)
    for x in read(historical)['rows']:
        if x['case'] in NATURAL and x['arm']=='rewritten_split': oldstates[x['case'],x['endpoint']]=x['state']
    data={(r['case'],r['endpoint'],r['arm']):r for r in read(HERE/'predictions.json')['rows']}
    assert len(data)==56
    joined=[]
    for (case,ep),lab in ref.items():
        records={a:{f:data[case,ep,a][f] for f in ['state','reason','evidence','missing','score_id']} for a in ARMS}
        joined.append({'case':case,'endpoint':ep,'group':'natural' if case in NATURAL else 'controls','reference':lab,
                       'sensitivity':details.get((case,ep),{}),'archive_split':oldstates[case,ep],'arms':records})
    def metrics(xs,a):
        pairs=[(r['arms'][a]['state'],r['reference']) for r in xs]
        return {'n':len(xs),'exact':sum(x==y for x,y in pairs),'known_violations':sum(y=='violated' for x,y in pairs),
                'missed':sum(y=='violated' and x!='violated' for x,y in pairs),'known_nonviolations':sum(y in ['satisfied','not_applicable'] for x,y in pairs),
                'false_penalties':sum(y in ['satisfied','not_applicable'] and x=='violated' for x,y in pairs),
                'reference_unknown':sum(y=='unknown' for x,y in pairs),'unknown_predictions':sum(x=='unknown' for x,y in pairs),'technical_missing':sum(x is None for x,y in pairs)}
    scopes={'natural_hard':[r for r in joined if r['group']=='natural' and r['endpoint']==TARGET],
            'natural_non_target':[r for r in joined if r['group']=='natural' and r['endpoint']!=TARGET],
            'control_pair_3':[r for r in joined if r['case'] in CONTROLS[:2]],'control_pair_9':[r for r in joined if r['case'] in CONTROLS[2:]]}
    save(HERE/'comparison.json',{'rows':joined,'summaries':{scope:{a:metrics(xs,a) for a in ARMS} for scope,xs in scopes.items()},
                    'archived_vs_live_replay_changes':[{'case':r['case'],'endpoint':r['endpoint']} for r in joined if r['arms'][ARMS[0]]['state']!=r['archive_split']],
                    'limitations':'Selected using known development outcomes, evaluating criterion repair conditional on enriched cases. No new generalization or selection-effect claim.'})
    lib.lock('comparison',[HERE/'predictions.lock.json',HERE/'comparison.json',art,ctrl,other,historical])


if __name__=='__main__':
    arg=argparse.ArgumentParser(description=__doc__)
    arg.add_argument('stage',choices=['prepare','score','analyze'])
    stage=arg.parse_args().stage
    {'prepare':prepare,'score':score,'analyze':analyze}[stage]()
