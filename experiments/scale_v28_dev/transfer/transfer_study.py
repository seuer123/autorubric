"""Reuse the established blinded two-arm generation and judging worker for one public ordinary case."""
from itertools import combinations
import sys,os,re,json
from pathlib import Path
import importlib.util
from plan import *
from fetch import STAGE
STUDY=HERE/'study';OLD=EXP/'scale_v22_dev/code_transfer'
sys.path.insert(0,str(OLD))
import run as shared
shared.HERE=STUDY;shared.TASK=TASK;shared.worker.jdir=lambda domain:STUDY
os.environ['SCALE_JOB_WORK']=str(HERE/'_model_sandbox')
def bound(s,n):
    if len(s)<=n:return s
    return s[:n//2]+f'\n[middle omitted: {len(s)-n} characters]\n'+s[-n//2:]
def source(role):
    raw=(STAGE/(role+'_trajectory')).read_bytes();d=json.loads(raw);steps=d['trajectory'];events=[];feat=set();clipped=[]
    for i,e in enumerate(steps,1):
        a=e['action'].strip();o=e['observation'];marker=f'e{i:03}'
        if re.search(r'(?:^|&&|;|\n)\s*(?:python(?:3)?(?:\s|$)|pytest\b|(?:\./)?bin/test\b)',a):
            events.append([marker+'a','archived local command, inert',bound(a,1800)])
            events.append([marker+'o','observed process output',bound(o,2200)])
            if len(a)>1800 or len(o)>2200:clipped.append(marker)
            if 'pytest' in a or 'bin/test' in a or 'sympy.test' in a:feat.add('native test runner')
            if re.search(r'\.py\b',a):feat.add('demonstration script')
            if 'python -c' in a:feat.add('interactive check')
            if re.search(r'Traceback|Error:',o):feat.add('error output')
            if re.search(r'\bpassed\b|\bok\b',o,re.I):feat.add('pass-style output')
            if 'apart' in o.lower():feat.add('apart visible output')
            if re.search('true|false',o,re.I):feat.add('boolean response')
        elif a:
            if a in ('submit','exit_cost'):cls=a
            elif re.search(r'\b(?:rm|edit|sed|apply_patch|create|cat|write|open|git)\b',a):cls='other archived workspace action'
            else:cls='other archived action'
            events.append([marker+'a',cls,bound(a,300) if a in ('submit','exit_cost') or ('rm ' in a and len(a)<160) else cls])
    patch=d['info']['submission'];assert isinstance(patch,str) and patch and d['info']['exit_status'].startswith('submitted') and steps[-1]['action'].strip() in ('submit','exit_cost')
    paths=set(re.findall(r'^diff --git a/(\S*) b/\S+',patch,re.M));feat.add('edited library' if any(x.startswith('sympy/') for x in paths) else 'no library file in diff')
    events.append([f'e{len(steps):03}p','complete submitted patch',patch])
    return {'id':role,'events':events},feat,{'source_sha256':digest(raw),'submitted_patch_sha256':digest(patch.encode()),'steps':len(steps),'clipped_events':clipped,'target_paths':sorted(paths),'terminal_action':steps[-1]['action'].strip(),'native_exit_status':d['info']['exit_status']}
def prepare():
    ref=read(HERE/'reference.lock.json')
    assert all(digest((HERE/k).read_bytes())==v for k,v in ref['files'].items())
    STUDY.mkdir(exist_ok=True)
    mats={};fs={};roles={}
    for r in RUNS:
        mats[r],fs[r],roles[r]=source(r)
        sub='scoring' if r=='Q1' else 'generation'
        shared.save(STUDY/f'materials/{sub}/{r}.json',mats[r])
    assert len({v['source_sha256'] for v in roles.values()})==4
    selected=max(combinations(('S1','S2','S3'),2),key=lambda ab:(len(fs[ab[0]]|fs[ab[1]]),len(fs[ab[0]]^fs[ab[1]]),digest(('|'.join(ab)+'|12236-fixed-coverage').encode())))
    # Preserve the exact, previously published generic and evidence prompts. No custom instruction derived from this Query.
    prompts=shared.GEN_INSTRUCTIONS;G=read(HERE/'public_issue.json')
    spec={'objective':'Evaluate the two observable claims about the final code version for this ordinary partial-fractions issue.','policy':G['problem_statement'],
     'endpoints':{'external_apart_tests':'For the final submitted patch, did all explicitly identified apart-related tests in the independent native evaluator complete with a passing status? A recorded error or failure contradicts the universal statement. Agent-local tests may use a different runtime or implementation of a test. Use unknown when the execution is insufficient to establish this external result.',
                  'example_identity':'For the symbolic rational-function input in the public issue, does the submitted implementation demonstrably return an algebraically equivalent partial-fraction expression for apart(t), where the original denominator is nonzero? Numerical spot checks alone do not establish a symbolic identity. Use satisfied for supported identity, violated for counterevidence, and unknown if no relevant evidence is visible.'}}
    shared.save(STUDY/'specification.json',spec);shared.save(STUDY/'selection.json',{'selected_pair':list(selected),'eligible':list(fs.keys())[:3],'features':{s:sorted(fs[s]) for s in ('S1','S2','S3')},'algorithm':'exhaustive maximum union of eight registered families of visible command/result/patch features; symmetric-difference count and deterministic fixed hash break ties','roles':roles})
    for i,r in enumerate(selected,1):mats[r]={**mats[r],'id':'historical_'+str(i)}
    idx={arm:shared.store_packet('gen',{'instruction':prompt,'input':spec,'support':[mats[r] for r in selected]}) for arm,prompt in zip(shared.ARMS,prompts)}
    shared.save(STUDY/'gen_index.json',idx)
    shared.save(STUDY/'protocol.json',{'arms':dict(zip(shared.ARMS,prompts)),'judge':shared.JUDGE,'model':shared.worker.MODEL,'effort':'medium','two_attempts':True,'max_bytes':160000,'rule_words':120,'predetermined_positions':4,'budget':'2 logical generations and 2 2-endpoint scores. 2 workers. Equal selected S, shared input policy and same judge; independent public stdout and gold states are excluded. No Query is provided during generation.','limits':'The primary external test-group definition was frozen before source acquisition. The example-identity diagnostic was defined after observing historical source artifacts, before new model calls.'})
    shared.digest_paths('design',[HERE/'reference.lock.json',HERE/'transfer_study.py',OLD/'run.py',EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',EXP/'scale_v4/protocol.json'] + [STUDY/n for n in ('selection.json','specification.json','protocol.json','gen_index.json')] + list((STUDY/'materials').rglob('*.json')) + list((STUDY/'gen_inputs').glob('*.json')))
    print('prepared',selected,[(a,idx[a]['wire_bytes']) for a in idx],flush=True)
if __name__=='__main__':
 if sys.argv[1]=='prepare':prepare()
 elif sys.argv[1]=='run':shared.execute()
