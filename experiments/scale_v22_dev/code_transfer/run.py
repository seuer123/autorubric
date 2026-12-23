"""Content-addressed paired generation and scoring; reference material is opened separately."""
from concurrent.futures import ThreadPoolExecutor
import os
import sys
from pathlib import Path
from materials import HERE,EXP,TASK
sys.path.insert(0,str(EXP/'scale_v1'))
import run_study as worker
from study_io import load,save,sha,key,packed

SOURCE=EXP/'scale_v1'
ARMS=('generic','evidence_boundary')
JUDGE=worker.JUDGE+' For an endpoint asking whether an observation occurred, missing instrumentation or an external outcome absent from this record is insufficient to conclude failure. Apply the supplied definitions identically.'
GEN_INSTRUCTIONS=[worker.GEN+' '+worker.VARIANT['direct'],worker.GEN+' '+load(EXP/'scale_v4/protocol.json')['instruction']]
weak_check=worker.checked_obj
def strict(raw,phase,packet):
    obj=weak_check(raw,phase,packet)
    if phase=='gen' and any(len(r['rule'].split())>120 for r in obj['criteria']):raise ValueError('120-word limit exceeded')
    return obj
worker.checked_obj=strict
worker.jdir=lambda domain:HERE
def digest_paths(stage,paths):
    save(HERE/(stage+'.lock.json'),{'stage':stage,'files':{os.path.relpath(p,HERE):sha(p) for p in sorted(set(paths))}})
def check(stage):
    for name,value in load(HERE/(stage+'.lock.json'))['files'].items():assert sha(HERE/name)==value,name
def store_packet(phase,p):
    wire=p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>'
    assert len(wire.encode())<=160000
    h=key(p);save(HERE/(phase+'_inputs')/(h+'.json'),p)
    return {'hash':h,'wire_bytes':len(wire.encode())}
def freeze():
    from materials import prepare
    prepare()
    save(HERE/'protocol.json',{'task':TASK,'scope':'Retrospective within-task transfer. Both fixed S are used in the same order. The independent source Q and historical S were disclosed cases selected on known external outcomes. No selection efficacy or population comparison.','arms':dict(zip(ARMS,GEN_INSTRUCTIONS)),'judge':JUDGE,'worker':worker.MODEL,'effort':'medium','word_limit_per_endpoint':120,'max_wire_bytes':160000,'max_attempts':2,'attempt_timeout_seconds':360,'budget':'2 logical generations + 2 scores, each score yields 2 jointly judged endpoints. Reuse byte-identical inputs; missing after 2 attempts remains missing. No repricing.','validation':'functional_pass compared to exact evaluator-patch hash plus named case status/stdout; reported_pass assessed solely from archived public delivery coverage. No test/status/score/ranking used in model inputs.','projection':'S: source action containing Python/pytest/bin/test command and paired tool observation, clipped to 1800/2200 characters with marked middle; terminal submit and complete final patch. Q: complete published final patch only and artifact channel availability. Nr of trials on Q = 1.'})
    s=[load(HERE/f'materials/generation/S{i}.json') for i in (1,2)]
    spec=load(HERE/'specification.json')
    index={a:store_packet('gen',dict(instruction=instr,input=spec,support=s)) for a,instr in zip(ARMS,GEN_INSTRUCTIONS)}
    save(HERE/'gen_index.json',index)
    digest_paths('design',[HERE/n for n in ('run.py','fetch_support.py','materials.py','protocol.json','provenance.json','specification.json','gen_index.json')]+list((HERE/'materials').rglob('*.json'))+list((HERE/'gen_inputs').glob('*.json'))+[SOURCE/'run_study.py',SOURCE/'study_io.py',EXP/'scale_v4/protocol.json'])
def jobs(phase,index):
    unique=sorted({row['hash'] for row in index.values()})
    print(phase,'unique jobs',len(unique),'pid',os.getpid(),flush=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for h,status in zip(unique,pool.map(worker.call_job,[('coding',phase,h) for h in unique])):print(phase,h[:12],status,flush=True)
def artifacts(phase):
    return list((HERE/(phase+'_outputs')).glob('*.json'))+list((HERE/'attempts'/phase).rglob('*.json'))
def execute():
    check('design')
    gen=load(HERE/'gen_index.json')
    jobs('gen',gen)
    digest_paths('generation',[HERE/'design.lock.json']+artifacts('gen'))
    check('generation')
    q=load(HERE/'materials/scoring/Q1.json')
    idx={}
    for a,r in gen.items():
        out=HERE/'gen_outputs'/(r['hash']+'.json')
        if out.exists():
            criteria=load(out)['output']['criteria']
            idx[a]=store_packet('score',{'instruction':JUDGE,'input':load(HERE/'specification.json'),'rubric':criteria,'queries':[q]})
    save(HERE/'score_index.json',idx)
    digest_paths('score_inputs',[HERE/'generation.lock.json',HERE/'score_index.json']+list((HERE/'score_inputs').glob('*.json')))
    check('score_inputs');jobs('score',idx)
    rows=[];costs=[]
    for arm in ARMS:
        for phase,index in [('gen',gen),('score',idx)]:
            info=index.get(arm,{})
            files=sorted((HERE/'attempts'/phase/info.get('hash','none')).glob('*.json'))
            costs.append(dict(arm=arm,phase=phase,**info,attempts=[load(f) for f in files]))
        h=idx.get(arm,{}).get('hash','none')
        op=HERE/'score_outputs'/(h+'.json')
        if op.exists():
            obj=strict(load(op)['raw'],'score',load(HERE/'score_inputs'/(h+'.json')))
            rows.extend(dict(task=TASK,arm=arm,**r) for r in obj['judgments'])
        else:
            rows.extend(dict(task=TASK,arm=arm,query='Q1',endpoint=e,state='missing',evidence=[],reason='No valid response in budget') for e in load(HERE/'specification.json')['endpoints'])
    save(HERE/'predictions.json',{'rows':rows})
    save(HERE/'usage.json',{'logical_rows':costs,'deduplication':'Count physical attempts once per phase and input hash.'})
    digest_paths('predictions',[HERE/'score_inputs.lock.json',HERE/'predictions.json',HERE/'usage.json']+artifacts('score'))
    for stage in ('design','generation','score_inputs','predictions'):check(stage)
    print('frozen',sha(HERE/'predictions.lock.json'),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='prepare':freeze()
    elif sys.argv[1]=='run':execute()
    elif sys.argv[1]=='verify':
        for stage in ('design','generation','score_inputs','predictions'):check(stage)
    else:raise ValueError('prepare/run/verify')
