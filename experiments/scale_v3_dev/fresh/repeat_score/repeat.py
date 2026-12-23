"""Repeated sealed-input scoring. This runner has no original prediction or reference reader."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
UP=ROOT.parent/'study';EXP=ROOT.parents[2];REPO=EXP.parent
sys.path[:0]=[str(EXP/'scale_v2_dev'),str(EXP/'scale_v1')]
import run as shared
import run_study as worker
from study_io import key,load,packed,save,sha

P=load(ROOT/'protocol.json')
ARMS=P['scope']['arms'];EPS=P['scope']['endpoints_together']
ROUNDS=P['scope']['replicates'];BD=P['budget']
def wire(packet):
    return (packet['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in packet.items() if k!='instruction'})+'\n</protocol_data>').encode()
def rel(path):return str(path.relative_to(REPO))
def rdir(r):return ROOT/('round_'+str(r))
def register(path,paths):shared.register(path,paths)
def validate(path):shared.verify(path)
def write_copy(path,raw):
    if path.exists():
        assert path.read_bytes()==raw
    else:
        path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
def prepare():
    el=UP/'evaluation_inputs.lock.json';gl=UP/'generation.lock.json';index=UP/'score_index.json'
    assert sha(el)==P['original_evaluation_inputs_lock_sha256'] and sha(gl)==P['original_generation_lock_sha256']
    upstream=load(el)['files'];assert upstream[rel(index)]==sha(index) and upstream[rel(gl)]==sha(gl)
    rows=[r for r in load(index) if r['arm'] in ARMS]
    positions={(r['task'],r['query'],r['arm']) for r in rows}
    tasks=sorted({r['task'] for r in rows});assert len(tasks)==6 and len(positions)==len(rows)==24
    for task in tasks:
        qs={r['query'] for r in rows if r['task']==task}
        assert len(qs)==2 and all((task,q,arm) in positions for q in qs for arm in ARMS)
    paths=[Path(__file__).resolve(),ROOT/'protocol.json',el,gl,index,EXP/'scale_v1/run_study.py',EXP/'scale_v1/study_io.py',EXP/'scale_v2_dev/run.py']
    sizes={};ident={}
    for r in rows:
        h=r['score_id'];src=UP/'score_inputs'/(h+'.json');raw=src.read_bytes()
        assert sha(src)==upstream[rel(src)]
        pack=load(src);body=wire(pack);assert key(pack)==h and pack['instruction']==worker.JUDGE
        assert list(pack['input']['endpoints'])==EPS and len(pack['queries'])==1
        q=pack['queries'][0];assert len(q['events'])==len(r['event_lookup']) and all(i[0] in r['event_lookup'] for i in q['events'])
        assert len(body)<=BD['max_wire_utf8_bytes']
        sizes[h]=len(body);ident[h]={'input_file_sha256':sha(src),'wire_sha256':sha256(body).hexdigest()}
        paths.append(src)
        for rep in ROUNDS:
            snapshot=rdir(rep)/'score_inputs'/src.name
            write_copy(snapshot,raw);paths.append(snapshot)
    assert len(sizes)==BD['unique_requests_per_round_before_retries']
    save(ROOT/'positions.json',{'rows':rows})
    save(ROOT/'input_audit.json',{'tasks':tasks,'logical_positions_per_replicate':len(rows),'endpoint_cells_per_replicate':len(rows)*len(EPS),
         'unique_packets_per_replicate':len(sizes),'wire_bytes_by_job':sizes,'input_file_and_wire_digests':ident,
         'duplicate_logical_positions_per_replicate':len(rows)-len(sizes),'new_calls_min_before_retries':len(sizes)*2})
    register(ROOT/'design.lock.json',paths+[ROOT/'positions.json',ROOT/'input_audit.json'])
    validate(ROOT/'design.lock.json')
def aggregate(counts):
    attempts=[v for vals in counts for v in vals];u=Counter()
    for a in attempts:u.update({k:v for k,v in a.get('usage',{}).items() if isinstance(v,int)})
    return {'attempts':len(attempts),'successful':sum(a['status']=='ok' for a in attempts),
            'failures':sum(a['status']=='failed' for a in attempts),'missing_usage':sum(not bool(a.get('usage')) for a in attempts),
            'usage':dict(u),'uncached_input_tokens':u['input_tokens']-u['cached_input_tokens'],
            'over_input_audit_target':sum(a.get('usage',{}).get('input_tokens',0)>48000 for a in attempts),
            'over_output_audit_target':sum(a.get('usage',{}).get('output_tokens',0)>3000 for a in attempts)}
def freeze(rep):
    folder=rdir(rep);rows=load(ROOT/'positions.json')['rows'];jobs=sorted({r['score_id'] for r in rows})
    attempts={h:[load(p) for p in sorted((folder/'attempts/score'/h).glob('*.json'))] for h in jobs}
    out=[];missing=[]
    for row in rows:
        h=row['score_id'];p=folder/'score_outputs'/(h+'.json');input_path=folder/'score_inputs'/(h+'.json')
        assert sha(input_path)==sha(UP/'score_inputs'/input_path.name)
        series=attempts[h];assert 1<=len(series)<=BD['max_attempts_per_job'] and all(a['model']==worker.MODEL for a in series)
        if not p.exists():
            assert len(series)==2 and all(a['status']=='failed' for a in series)
            for ep in EPS:missing.append({'replicate':rep,'task':row['task'],'query':row['query'],'arm':row['arm'],'endpoint':ep,'score_id':h,'reason':'both_allowed_attempts_failed'})
            continue
        j=load(p);inp=load(input_path);assert key(inp)==h==j['packet_sha256'] and j['model_requested']==worker.MODEL and not j['tool_events']
        assert series[-1]['status']=='ok' and series[-1]['started']==j['started']
        assert shared.checked(j['raw'],'score',inp)==j['output']
        for judgment in j['output']['judgments']:
            out.append({'replicate':rep,'task':row['task'],'query':row['query'],'arm':row['arm'],'endpoint':judgment['endpoint'],
                 'gen_id':row['gen_id'],'score_id':h,'state':judgment['state'],
                 'source_event_ids':[row['event_lookup'][eid] for eid in judgment['evidence']],'reason':judgment['reason']})
    assert len(out)+len(missing)==48
    save(folder/'predictions.json',{'rows':out,'missing':missing})
    costs={'replicate':rep,'logical_positions':len(rows),'logical_endpoint_cells':48,'missing_endpoint_cells':len(missing),
           'physical':aggregate(attempts.values()),'virtual_by_arm':{a:aggregate([attempts[r['score_id']] for r in rows if r['arm']==a]) for a in ARMS}}
    save(folder/'costs.json',costs)
    register(folder/'predictions.lock.json',[ROOT/'design.lock.json',folder/'predictions.json',folder/'costs.json',
              *(folder/'score_outputs').glob('*.json'),*(folder/'attempts/score').glob('*/*.json')])
    validate(folder/'predictions.lock.json')
def run(rep):
    validate(ROOT/'design.lock.json')
    folder=rdir(rep)
    if (folder/'predictions.lock.json').exists():
        validate(folder/'predictions.lock.json');return
    worker.jdir=lambda _:folder;worker.checked_obj=shared.checked
    try:worker.run_jobs('fresh-repeat-'+str(rep),'score',BD['workers'])
    except RuntimeError:
        # Native worker exhausts both tries then raises only after all jobs have been attempted.
        # freeze() will reject any other failure, rather than silently marking it as an expected miss.
        pass
    freeze(rep)
def combine():
    rows=[];missing=[];sources=[ROOT/'design.lock.json'];timestamps={}
    all_cost=[]
    for rep in ROUNDS:
        d=rdir(rep);f=d/'predictions.lock.json';validate(f);sources.append(f)
        p=load(d/'predictions.json');rows+=p['rows'];missing+=p['missing']
        c=load(d/'costs.json');all_cost.append(c)
        for receipt in (d/'attempts/score').glob('*/*.json'):
            j=load(receipt);h=receipt.parent.name;k=(h,receipt.name)
            assert j['started'] not in timestamps.setdefault(k,[]),'Cross-replicate receipt timestamp duplicated'
            timestamps[k].append(j['started'])
    assert len(rows)+len(missing)==96 and sum(c['physical']['attempts'] for c in all_cost)<=BD['max_physical_attempts_total_including_retries']
    assert len({(r['replicate'],r['task'],r['query'],r['endpoint'],r['arm']) for r in rows+missing})==96
    save(ROOT/'predictions.json',{'rows':rows,'missing':missing})
    save(ROOT/'costs.json',{'planned_logical_positions':48,'required_endpoint_cells':96,'completed_endpoint_cells':len(rows),
                            'per_replicate':all_cost,'no_reused_attempts_across_rounds':True})
    register(ROOT/'predictions.lock.json',sources+[ROOT/'costs.json',ROOT/'predictions.json'])
    validate(ROOT/'predictions.lock.json')
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['prepare','round1','round2','combine','all','verify']);opts=ap.parse_args()
    if opts.stage in ('prepare','all'):prepare()
    if opts.stage in ('round1','all'):run(1)
    if opts.stage in ('round2','all'):run(2)
    if opts.stage in ('combine','all'):combine()
    if opts.stage=='verify':
        validate(ROOT/'design.lock.json')
        for rep in ROUNDS:freeze(rep)
        combine()
