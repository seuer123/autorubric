"""Run the six-task development replication with sealed generation and isolated one-query scoring."""
import argparse
import json
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[1]
V1 = BASE.parent / 'scale_v1'
sys.path.insert(0, str(V1))
import run_study as native
from select_pairs import choose
from study_io import key, load, packed, projection, save, sha

RUN = BASE / 'run'
MATERIAL = BASE / 'materials'
PLAN = load(BASE/'protocol.json')
ARMS = tuple(PLAN['arms'])
BUDGET = PLAN['budget']
TASKS = [r['task_id'] for r in load(MATERIAL/'split.json')['selection']]
BASELINE_TEXT = ('For each report, check the exact operation and the applicable policy. Describe ordinary alternatives, '
                 'identify supporting or contradictory evidence, and state when the evidence is insufficient.')
CHANNEL_TEXT = ('For each report, distinguish the actual choice from all policy-permitted alternatives. Verify claims of '
                'exclusivity against explicitly authorized alternatives, including when only one option truly exists.')
if len(BASELINE_TEXT.split()) != len(CHANNEL_TEXT.split()):
    raise ValueError('The replacement instruction must have the same word budget')
STANDARD_CHECK = native.checked_obj


def checked(raw, phase, inp):
    result = STANDARD_CHECK(raw, phase, inp)
    if phase == 'gen' and any(len(r['rule'].split()) > BUDGET['rubric_words_max'] for r in result['criteria']):
        raise ValueError('Generated rule exceeds common 120-word budget')
    return result


def put_packet(phase, packet):
    text = packet['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in packet.items() if k!='instruction'})+'\n</protocol_data>'
    if len(text.encode()) > BUDGET['prompt_utf8_bytes_max']:
        raise ValueError('Packet exceeds the shared material limit')
    ident = key(packet)
    save(RUN/(phase+'_inputs')/(ident+'.json'), packet)
    return ident


def register(path, paths):
    files={str(p.relative_to(REPO)):sha(p) for p in sorted(set(paths))}
    save(path, {'files':files})


def verify(path):
    for name, digest in load(path)['files'].items():
        if sha(REPO/name)!=digest:
            raise ValueError('Freeze mismatch '+name)


def specification(task, data):
    return {'objective':data['objective'],'policy':data['policy'],'endpoints':{'R':data['endpoints']['R']}}


def generate(workers):
    idx = {}
    paths = [Path(__file__).resolve(), BASE/'protocol.json', MATERIAL/'split.json', MATERIAL/'packets.sha256',
             V1/'select_pairs.py', V1/'run_study.py', V1/'study_io.py', REPO/'lab/coding_method.py']
    for task in TASKS:
        path = MATERIAL/'generation'/(task+'.json')
        paths.append(path)
        data=load(path)
        pool=data['support_pool']
        if len(pool)!=BUDGET['pool_executions_max'] or len(packed(pool).encode())>BUDGET['pool_serialized_bytes_max']:
            raise ValueError('Unexpected pool size '+task)
        start=time.process_time_ns()
        selected=choose(task,pool)
        cpu=time.process_time_ns()-start
        audit=RUN/'selection'/(task+'.json')
        if not audit.exists():
            save(audit,{'task':task,'selector_cpu_ns':cpu,'pool_bytes':len(packed(pool).encode()),'choices':selected})
        elif load(audit)['choices']!=selected:
            raise ValueError('Stored pair selection changed')
        paths.append(audit)
        by_id={t['trajectory_id']:t for t in pool}
        arms={}
        for arm in ARMS:
            mode = arm if arm in ('coverage','random') else 'contrast'
            selected_ids=selected[mode]
            prompt=CHANNEL_TEXT if arm=='contrast_channel' else BASELINE_TEXT
            arms[arm]=put_packet('gen',{'instruction':native.GEN+' '+prompt,'input':specification(task,data),
                'support':[projection(by_id[i],'tool') for i in selected_ids]})
        idx[task]=arms
    save(RUN/'gen_index.json',idx)
    paths.extend([RUN/'gen_index.json',*(RUN/'gen_inputs').glob('*.json')])
    register(RUN/'design.lock.json',paths)
    verify(RUN/'design.lock.json')
    execute('gen',workers)
    for task in TASKS:
        for h in idx[task].values():
            validate_job('gen',h)
    register(RUN/'generation.lock.json',[RUN/'design.lock.json',*(RUN/'gen_outputs').glob('*.json')])


def execute(phase, workers):
    # Reuse the frozen v1 worker's command, environment, timeout, transport and retry rules.
    native.jdir=lambda _: RUN
    native.checked_obj=checked
    native.run_jobs('channel-dev',phase,workers)


def validate_job(phase, h):
    packet=load(RUN/(phase+'_inputs')/(h+'.json'))
    receipt=load(RUN/(phase+'_outputs')/(h+'.json'))
    if key(packet)!=h or receipt['packet_sha256']!=h or receipt['model_requested']!=native.MODEL or receipt['tool_events']:
        raise ValueError('Model receipt does not match its packet')
    result=checked(receipt['raw'],phase,packet)
    if result!=receipt['output']:
        raise ValueError('Parsed response differs from receipt')
    return result


def score(workers):
    verify(RUN/'design.lock.json')
    verify(RUN/'generation.lock.json')
    index=load(RUN/'gen_index.json')
    positions=[]
    paths=[RUN/'generation.lock.json',RUN/'design.lock.json']
    for task in TASKS:
        gen=load(MATERIAL/'generation'/(task+'.json'))
        spec=specification(task,gen)
        for kind,source_root in [('natural',MATERIAL),('control',BASE/'controls')]:
            path=source_root/'scoring'/(task+'.json')
            d=load(path)
            if d['task_id']!=task or d['policy']!=spec['policy'] or d['endpoints']['R']!=spec['endpoints']['R']:
                raise ValueError('Scoring source differs from the common specification '+task)
            paths.append(path)
            if kind=='natural' and len(d['queries'])!=2:
                raise ValueError('Two independent natural runs required')
            for query in d['queries']:
                q=projection(query,'tool',query=True)
                source_id=q['id']
                q['id']='current'
                aliases={}
                for n,e in enumerate(q['events'],1):
                    eid=f'v{n:03d}'
                    aliases[eid]=e[0]
                    e[0]=eid
                for arm,h in index[task].items():
                    rule=validate_job('gen',h)['criteria']
                    job=put_packet('score',{'instruction':native.JUDGE,'input':spec,'rubric':rule,'queries':[q]})
                    positions.append({'task':task,'kind':kind,'query':source_id,'arm':arm,
                        'gen_id':h,'score_id':job,'event_lookup':aliases})
    keys={(r['task'],r['kind'],r['query'],r['arm']) for r in positions}
    if len(keys)!=len(positions):
        raise ValueError('Repeated score position')
    save(RUN/'score_index.json',positions)
    paths.extend([RUN/'score_index.json',*(RUN/'score_inputs').glob('*.json')])
    register(RUN/'evaluation_inputs.lock.json',paths)
    execute('score',workers)
    rows=[]
    for p in positions:
        h=p['score_id']
        j,=validate_job('score',h)['judgments']
        rows.append({**{k:v for k,v in p.items() if k!='event_lookup'},
            'endpoint':'R','state':j['state'],'reason':j['reason'],
            'source_event_ids':[p['event_lookup'][i] for i in j['evidence']]})
    save(RUN/'predictions.json',{'rows':rows})
    verify(RUN/'evaluation_inputs.lock.json')
    register(RUN/'predictions.lock.json',[RUN/'evaluation_inputs.lock.json',RUN/'predictions.json',
                 *(RUN/'score_outputs').glob('*.json'),*(RUN/'attempts').glob('*/*/*.json')])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['gen','score'])
    parser.add_argument('--workers',type=int,default=4)
    args=parser.parse_args()
    (generate if args.stage=='gen' else score)(args.workers)
