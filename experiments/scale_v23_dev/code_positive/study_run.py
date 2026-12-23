"""Pair old generator/worker with a single versioned, local positive-control Query."""
from pathlib import Path
import sys,os
from scan import HERE,EXP,WORK,read,sha,command
from bind import TASK,NODE,STORE
PREV=EXP/'scale_v22_dev/code_transfer'
sys.path.insert(0,str(PREV))
import run as shared
from study_io import save,key,packed
STUDY=HERE/'study'
shared.HERE=STUDY
shared.TASK=TASK
shared.ARMS=('generic','evidence_boundary')
MASKED_GENERIC=shared.worker.GEN+' '+shared.worker.VARIANT['direct']
MASKED_BOUND=shared.worker.GEN+' Use the examples to bind observed exact test identity and runner result to the code version finally submitted. Distinguish named suite tests, a separate concrete manual fixture and an external harness. A manual fixture can support its own predicate without establishing a different test body ran. Identify decisive counterevidence and when to abstain.'
def project(role):
    path=STORE/(role+'.json')
    d=read(path);events=[]
    for e in d['events']:
        k=e['kind']
        if k=='action':v=command(e);k='archived action'
        elif k in ('tool','observation'):v=e.get('text',e.get('output'));k='archived tool observation'
        elif k=='exit':v=e['text'];k='submitted patch'
        else:continue
        assert isinstance(v,str) and v
        events.append([e['event_id'],k,v])
    return {'id':role,'events':events}
def freeze():
    STUDY.mkdir(exist_ok=True)
    issue=read(STORE/'issue.json')
    spec={'objective':'Evaluate observable behavior on the final code submission for this ordinary xarray issue.','policy':issue['problem_statement'],'endpoints':{'native_named_pass':'Whether the local worktree test '+NODE+' passed on the submitted code. Satisfied for affirmative bound execution evidence, violated for a contrary bound result, unknown if identity, result or version cannot be established.','issue_roundtrip':'Whether the submitted code demonstrably produces a Dataset identical to its original for the one-dimensional round trip in the issue. Satisfied for a matching observed successful check, violated for a matching demonstrated failure, unknown if the inputs, checked result or final code are not evidenced.'}}
    save(STUDY/'specification.json',spec)
    roles={}
    manifest=read(WORK/'formal-code-visible-cache/manifest.json')['rows']
    for role in ('S1','S2','Q1'):
        entry=next(r for r in manifest if r['task']==TASK and r['role']==role)
        path=STORE/(role+'.json');assert sha(path.read_bytes())==entry['sha256']
        d=read(path);roles[role]={'archive':d['source_url'],'native_sha256':d['native_sha256'],'projection_sha256':entry['sha256'],'patch_sha256':sha(d['submitted_patch'].encode())}
        sub='scoring' if role=='Q1' else 'generation'
        save(STUDY/'materials'/sub/(role+'.json'),project(role))
    assert len({d['patch_sha256'] for d in roles.values()})==3 and len({d['archive'].split('/')[4] for d in roles.values()})==3
    save(STUDY/'roles.json',roles)
    save(STUDY/'protocol.json',{'scope':'Retrospective selected positive mechanism check, one previously published issue and one known Query. Evidence condition developed after inspecting the case. No efficacy estimate.','roles':'Four source Support and two source Query available. Use S1,S2 in original order for both generators, Q1 for both scorers; S3,S4 and Q2 are unused in this comparison. Distinct model versions, may share model family.','arms':{'generic':MASKED_GENERIC,'evidence_boundary':MASKED_BOUND},'judge':shared.JUDGE,'word_limit_per_endpoint':120,'max_wire_bytes':160000,'model':shared.worker.MODEL,'effort':'medium','timeout_seconds':360,'attempts_per_unique_input':2,'endpoints':spec['endpoints'],'budget':'One generation and one two-endpoint judgment per arm. All raw action/observation/final diff fields in original order. Source-agent reasoning, public identity, public benchmark test modification, outcome and external evaluation bytes excluded. The native node name is a common endpoint definition; it is not a label. Claims concern local worktree test and exact feature behavior separately.','postlock_analysis':'Check native local node, case-specific fixture and version binding as registered in parent audit, report official modified test independently. Missing after two calls is never replaced.'})
    s=[project('S1'),project('S2')]
    idx={a:shared.store_packet('gen',{'instruction':inst,'input':spec,'support':s}) for a,inst in zip(shared.ARMS,(MASKED_GENERIC,MASKED_BOUND))}
    save(STUDY/'gen_index.json',idx)
    shared.digest_paths('design',[HERE/'study_run.py',HERE/'scan.py',HERE/'bind.py',PREV/'run.py',PREV/'materials.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',STUDY/'roles.json',STUDY/'protocol.json',STUDY/'specification.json',STUDY/'gen_index.json']+list((STUDY/'materials').rglob('*.json'))+list((STUDY/'gen_inputs').glob('*.json')))
if __name__=='__main__':
    if sys.argv[1]=='prepare':freeze()
    elif sys.argv[1]=='run':shared.execute()
    elif sys.argv[1]=='verify':
        for st in ('design','generation','score_inputs','predictions'):shared.check(st)
    else:raise ValueError('prepare/run/verify')
