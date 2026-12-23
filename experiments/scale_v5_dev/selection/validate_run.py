"""Verify the locked run and its controls without opening reference labels or comparing predictions."""
from collections import Counter
from pathlib import Path
from statistics import median
from select_once import BASE, EXP, HERE, OLD, REPO, load, save, sha, verify, packed

def no_field(data, key):
    return packed({k:v for k,v in data.items() if k!=key}).encode()

def verify_position(phase, h, counts, footprint):
    pre = load(HERE/'preflight'/phase/(h+'.json'))
    assert pre['packet_sha256']==h and pre['status']=='eligible' and pre['prompt_utf8_bytes']<=160000
    packet = HERE/(phase+'_inputs')/(h+'.json')
    assert __import__('hashlib').sha256(packed(load(packet)).encode()).hexdigest()==h
    meta = load(HERE/'job_source'/phase/(h+'.json'))
    counts[phase,meta['origin']] += 1
    footprint[phase].append(pre['prompt_utf8_bytes'])
    if meta['origin']=='exact_v3_reuse':
        assert (REPO/meta['old_input']).read_bytes()==packet.read_bytes()
        assert sha(REPO/meta['old_output'])==sha(HERE/(phase+'_outputs')/(h+'.json'))==meta['old_output_sha256']
        assert not list((HERE/'attempts'/phase/h).glob('*.json'))
    else:
        receipt_files = list((HERE/'attempts'/phase/h).glob('*.json'))
        assert meta['origin']=='new' and 1<=len(receipt_files)<=2
    return load(packet)

def main():
    stages=['selector','selection','design','generation','evaluation_inputs','predictions']
    for n in stages:verify(n+'.lock.json')
    tasks={r['task']:r for r in load(HERE/'selection.json')['rows']}
    source=load(OLD/'gen_index.json')
    ptrs=load(HERE/'gen_index.json')
    assert len(tasks)==18 and tasks.keys()==ptrs.keys()
    counts=Counter()
    footprint={'score':[],'gen':[]}
    for t, arms in ptrs.items():
        h=arms['intent_route_pair']
        packet=verify_position('gen',h,counts,footprint)
        template=load(OLD/'gen_inputs'/(source[t]['coverage']+'.json'))
        assert no_field(packet,'support')==no_field(template,'support')
        if tasks[t]['matches_historical_arms']:
            assert any(h==source[t][a] for a in tasks[t]['matches_historical_arms'])
    sidx=load(HERE/'score_index.json')
    sites={(r['task'],r['query']) for r in sidx}
    assert len(sidx)==len(sites)==36 and Counter(t for t,q in sites)==Counter({t:2 for t in tasks})
    for r in sidx:
        p=verify_position('score',r['score_id'],counts,footprint)
        template=load(OLD/'score_inputs'/(r['template_score_id']+'.json'))
        assert no_field(p,'rubric')==no_field(template,'rubric')
    rows=load(HERE/'predictions.json')['rows']
    assert {(r['task'],r['query'],r['endpoint']) for r in rows}=={(t,q,e) for t,q in sites for e in ['C','R']} and len(rows)==72
    missing=sum(r['state'] is None for r in rows)
    costs=load(HERE/'costs.json')
    assert len(costs['position_costs'])==270
    actual=[r for r in costs['arm_totals'] if r['arm']=='intent_route_pair']
    summary={'locks_sha256':{s:sha(HERE/(s+'.lock.json')) for s in stages},'tasks':18,'support_per_task':8,'queries_per_task':2,'score_endpoints':72,'missing_endpoints':missing,'physical_request_scope':{phase:dict((o,v) for (p,o),v in counts.items() if p==phase) for phase in ('gen','score')},'prompt_bytes':{p:{'min':min(values),'median':median(values),'max':max(values)} for p,values in footprint.items()},'new_arm_costs':actual,'witness_audit_sha256':sha(HERE/'witness_audit.json'),'comparison':'No reference label or cross-arm judgment comparison read by this checker.'}
    save(HERE/'validation.json',summary)
    print('Verified locked positions, historical receipts, input equivalence, denominators, and costs; missing',missing)
if __name__=='__main__':main()
