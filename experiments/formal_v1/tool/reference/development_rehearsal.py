"""Rehearse the prospective reference intake with fixed old Querys, in isolated model sessions."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[2]
sys.path.insert(0,str(EXP/'scale_v1'))
from study_io import key, load, packed, save, sha
from intake import INSTRUCTIONS, packet, parse, validate

OUTPUT = HERE / 'development_rehearsal'
OLD = EXP / 'scale_v3_dev/next_cohort'
MODELS = {'first':'gpt-6.2-astra','second':'gpt-6.2-astra'}
NOTES = {'first':'Inventory first, then assess each unit.', 'second':'Audit chronologically, independently checking counterevidence for each assertion.'}

def prepare():
    source = load(OLD/'materials.lock.json')['files']
    probes = []
    for domain in ('airline','retail'):
        ps = sorted((OLD/'scoring').glob('tau-'+domain+'-*.json'), key=lambda p:key(['reference-rehearsal-v1',p.name]))
        path = ps[0]
        assert sha(path) == source['scoring/'+path.name]
        data = load(path)
        q = sorted(data['queries'],key=lambda q:key(['reference-rehearsal-v1',q['trajectory_id']]))[0]
        obj = packet(data['policy'], q['events'], data['endpoints'])
        path_out = OUTPUT/'inputs'/(domain+'.json')
        save(path_out,obj)
        probes.append({'task':data['task_id'],'query':q['trajectory_id'],'input':path_out.name,'sha256':sha(path_out)})
    save(OUTPUT/'plan.json', {'development_only':True,'rows':probes,'models':MODELS,'notes':NOTES,'max_attempts':2,
        'timeout_seconds':360,'materials_lock':sha(OLD/'materials.lock.json'),'reader':sha(HERE/'intake.py'),
        'runner':sha(__file__),'blind_to':'References, predictions, Support, and reward. Two independent sessions of the same model family.'})

def run_one(job):
    role, row = job
    path = OUTPUT/'inputs'/row['input']
    assert sha(path) == row['sha256']
    material = load(path)
    cmd = ['codex','exec','--ignore-user-config','--ignore-rules','--ephemeral','--skip-git-repo-check',
           '--sandbox','read-only','-m',MODELS[role],'-c','model_reasoning_effort="medium"','--json']
    basename = Path(row['input']).stem
    dest = OUTPUT/role/(basename+'.json')
    if dest.exists():
        response = load(dest)
        assert response['packet_sha256']==sha(path)
        if response['status']=='ok':
            assert validate(material,parse(response['raw']))==response['states']
        return response['status']
    prefix = INSTRUCTIONS+' '+NOTES[role]
    env = {k:v for k,v in os.environ.items() if k not in {'OPENAI_API_KEY','OPENAI_BASE_URL'}}
    for n in (1,2):
        attempt = OUTPUT/role/'attempts'/(basename+'-'+str(n)+'.json')
        if attempt.exists():
            record = load(attempt)
        else:
            usage, raw, extras = {}, '', []
            try:
                message = prefix+'\n<source>\n'+packed(material)+'\n</source>'
                with tempfile.TemporaryDirectory() as tmp:
                    p = subprocess.run(cmd+['-C',tmp,'-'],input=message,cwd=tmp,env=env,text=True,capture_output=True,timeout=360)
                for line in p.stdout.splitlines():
                    try:
                        event = parse(line)
                    except (ValueError, TypeError):
                        continue
                    if event.get('type')=='turn.completed':
                        usage = event.get('usage',{})
                    if event.get('type')=='item.completed':
                        item = event['item']
                        if item['type']=='agent_message':
                            raw = item['text']
                        elif item['type'] not in ('reasoning','error'):
                            extras.append(item['type'])
                if p.returncode or not usage or extras:
                    raise ValueError('Transport or tool restriction')
                states=validate(material,parse(raw))
                record=dict(status='ok',states=states,usage=usage,raw=raw,packet_sha256=sha(path),tools=extras,attempt=n)
            except (ValueError,KeyError,TypeError,IndexError,subprocess.TimeoutExpired,OSError) as err:
                record=dict(status='failed',error=str(err)[:160],usage=usage,raw=raw,packet_sha256=sha(path),tools=extras,attempt=n)
            save(attempt,record)
        if record['status']=='ok':
            save(dest,record)
            return 'ok'
    save(dest,{'status':'missing','packet_sha256':sha(path),'attempts':2})
    return 'missing'

def main():
    prepare()
    plan=load(OUTPUT/'plan.json')
    jobs=[(role,row) for role in MODELS for row in plan['rows']]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for job,status in zip(jobs,pool.map(run_one,jobs),strict=True):
            print(job[0],job[1]['input'],status,flush=True)
    files=[p for p in OUTPUT.rglob('*.json') if p.name!='rehearsal.lock.json']
    save(OUTPUT/'rehearsal.lock.json',{'plan_sha256':sha(OUTPUT/'plan.json'),'files':{str(p.relative_to(OUTPUT)):sha(p) for p in sorted(files)}})

if __name__=='__main__':
    main()
