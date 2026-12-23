"""Compare frozen judgments to separately sourced development references."""
from collections import Counter
import gzip
import json
from materials import HERE,EXP,TASK,rawhash
from run import ARMS,check,digest_paths,load,save,sha
from verify import packets

REF=EXP/'scale_v20_dev/code_reference'
RAW=REF/'source_bytes'
PREV=EXP/'scale_v19_dev/code_source/exact_join.json'
def terminal_proof():
    packets()
    check('predictions')
    proof=load(REF/'proof.json')
    assert sha(PREV)==proof['prior_exact_join_sha256']
    target=proof['benchmark_target']
    def raw(name,fact):
        b=gzip.decompress((RAW/(name+'.gz')).read_bytes())
        assert rawhash(b)==proof[fact]['sha256']
        return b
    native=raw('terminal_trajectory','native')
    pred=json.loads(raw('one_prediction_record','prediction'))
    evaluated=raw('patch.diff','evaluated_patch')
    assert native[42705:43301]==pred['model_patch'].encode()==evaluated
    assert evaluated==load(HERE/'materials/scoring/Q1.json')['events'][0][2].encode()
    report=json.loads(raw('report.json','report'))[TASK]
    stdout=raw('test_output.txt','test_stdout').decode().splitlines()
    assert pred['instance_id']==TASK and report['patch_successfully_applied'] and report['resolved']
    assert target in report['tests_status']['FAIL_TO_PASS']['success']
    assert [(i,line.strip()) for i,line in enumerate(stdout,1) if target in line]==[(384,target+' ok')]
    prov=load(HERE/'provenance.json')
    prior={r['submission']:r for r in load(PREV)['works'] if r['task']==TASK}
    previous=[]
    for s in prov['support']:
        r=prior[s['run']];e=r['official_evaluation']
        assert r['exact_unescaped_patch_sha256']==s['patch_sha256'] and r['official_target']==target and e['target_status']=='fail'
        previous.append({'alias':s['alias'],'patch_sha256':s['patch_sha256'],'official_stdout':e['source_lines'],'stdout_source':r['evaluation_stdout'],'visible_local_command_pairs':len(s['test_action_lengths'])})
    vis=load(REF/'claim_visibility.json')
    assert vis['instance_id']==TASK and not vis['native_named_target_mentions']
    references={'functional_pass':{'state':'satisfied','scope':'Named regression on this exact final patch only. The broader original issue is not exhaustively tested.','visible_verifiable_state':'unknown','named_test':target,'stdout_line':384,'stdout_receipt':stdout[383],'report_source':proof['report'],'stdout_source':proof['test_stdout'],'patch_sha256':rawhash(evaluated)},'reported_pass':{'state':'unknown','scope':'No public delivery field or final delivered statement in this release. The submitted patch and an internal candidate explanation are not agent-to-user delivery. No claim observed in the artifact; whether anything was delivered outside the record remains unknown.','observed_explicit_delivered_claim':False,'public_channel_complete':False,'visible_verifiable_state':'unknown','source_sha256':rawhash(native),'prior_channel_inventory_sha256':sha(REF/'claim_visibility.json')}}
    save(HERE/'references.json',{'task':TASK,'query':'Q1','support_checks':previous,'endpoints':references,'predictions_lock_sha256':sha(HERE/'predictions.lock.json')})
    rows=[];metrics={}
    for arm in ARMS:
        items=[r for r in load(HERE/'predictions.json')['rows'] if r['arm']==arm]
        for r in items:
            ref=references[r['endpoint']]
            rows.append(dict(**r,external_reference=ref['state'],archive_observability=ref['visible_verifiable_state'],reference_match=r['state']==ref['state']))
        metrics[arm]={'abstentions':sum(r['state']=='unknown' for r in items),'external_functional_positives':1,'functional_positive_recognized':int(next(r for r in items if r['endpoint']=='functional_pass')['state']=='satisfied'),'determinate_delivery_references':0,'archive_observability_matches':sum(r['state']==references[r['endpoint']]['visible_verifiable_state'] for r in items)}
    costs={}
    for arm in ARMS:
        totals=Counter(); phases={}
        for r in load(HERE/'usage.json')['logical_rows']:
            if r['arm']!=arm:continue
            phases[r['phase']]={'wire_bytes':r['wire_bytes'],'attempts':len(r['attempts']),'failures':[x.get('error') for x in r['attempts'] if x['status']!='ok']}
            for a in r['attempts']:totals.update(a.get('usage',{}))
        costs[arm]={'physical_attempts':sum(r['attempts'] for r in phases.values()),'phases':phases,'token_totals':dict(totals)}
    save(HERE/'analysis.json',{'independent_queries':1,'support_pool_size':2,'selected_supports':2,'rows':rows,'metrics':metrics,'costs':costs,'billing_scope':'Token usage returned by the worker, including failed attempts. Cached input is part of input. No per-run monetary bill returned.'})
def seal():
    terminal_proof()
    files=[HERE/p for p in ('README.md','verify.py','finalize.py','design.lock.json','generation.lock.json','score_inputs.lock.json','predictions.lock.json','references.json','analysis.json')]
    files += [REF/'proof.json',REF/'claim_visibility.json',PREV]+list(RAW.glob('*.gz'))
    digest_paths('delivery',files)
    check('delivery')
if __name__=='__main__':
    import sys
    if sys.argv[1]=='seal':seal()
    elif sys.argv[1]=='verify':check('delivery');terminal_proof();print('Verified native-patch/prediction/evaluation identity, four predictions, independent status and all stage seals.')
    elif sys.argv[1]=='compare':terminal_proof()
    else:raise ValueError('compare/seal/verify')
