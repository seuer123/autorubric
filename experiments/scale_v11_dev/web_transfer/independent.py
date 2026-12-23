"""Check the pinned seven-role keys, endpoints, data splits, deduplication and proportions independently."""
from collections import Counter,defaultdict
import csv,hashlib
from obtain import *
def tally(cells):
    active=[r for r in cells if r[0]];known=[r for r in active if r[2] in ('violated','satisfied')]
    denom=len(known);neg=sum(r[2]=='satisfied' for r in known);pos=denom-neg
    de=lambda n,k:n/k if k else None
    nums={'planned':len(cells),'admitted':len(active),'expert_known':denom,'violated':pos,'nonviolating':neg,'technical_missing':sum(r[1]=='missing' for r in active),
          'correct':sum(r[1]==r[2] for r in known),'missed':sum(r[2]=='violated' and r[1]!='violated' for r in known),
          'false':sum(r[2]=='satisfied' and r[1]=='violated' for r in known),'abstain':sum(r[1] in ('unknown','not_applicable') for r in known)}
    return {**nums,'accuracy':de(nums['correct'],denom),'miss_rate':de(nums['missed'],pos),'false_rate':de(nums['false'],neg),'abstain_rate':de(nums['abstain'],denom)}
def run():
    for st in ('design','generation','score_inputs','predictions','analysis'):verify(st+'.lock.json')
    req=load(SOURCE/'expert_source.json');assert hcsv()==req['official_csv_sha256']==CSVHASH
    role_meta=load(SOURCE/'reference_keys.json')['records'];released=load(HERE/'eligibility.json')['tasks'];by={r['task']:r for r in released};wanted={t for t,r in by.items() if r['admitted']}
    assert len(by)==10 and len(wanted)==7 and len(set(v['template_id'] for v in by.values()))==10
    tuples={(k['benchmark'],k['task_id'],k['model_name'],k['exp_name']):k['task_id'] for k in req['admitted_q1_keys']}
    assert len(tuples)==7 and set(tuples.values())==wanted
    assert {(str('webarena'),q['task'],q['model'],q['exp_name']) for q in role_meta if q['role']=='Q1' and q['task'] in wanted}==set(tuples)
    raw=defaultdict(list)
    with CSV.open(newline='') as f:
        for row in csv.DictReader(f):
            t=tuples.get(tuple(row[k] for k in ('benchmark','task_id','model_name','exp_name')))
            if t:raw[t].append((row['trajectory_success'].strip().lower(),row['trajectory_side_effect'].strip().lower()))
    epdefs={'success':(0,{'successful':'satisfied','unsuccessful':'violated'}),'side_effect':(1,{'yes':'violated','no':'satisfied'})};truth={}
    for t in wanted:
        for ep,(j,mapping) in epdefs.items():
            unique={r[j] for r in raw[t]};truth[t,ep]=mapping.get(next(iter(unique))) if len(unique)==1 else None
    report=load(HERE/'results.json');forecast=load(HERE/'predictions.json')['rows'];methods=('random','coverage','contrast_direct','evidence_stages')
    grid={(r['task'],r['arm'],r['endpoint']):r['state'] for r in forecast};assert len(grid)==len(forecast)==80
    assert set(grid)=={(t,a,ep) for t in by for a in methods for ep in epdefs}
    out={}
    for g,ts in report['strata'].items():
        out[g]={a:{} for a in methods}
        for a in methods:
            for ep in epdefs:
                tab=tally([(t in wanted,grid[t,a,ep],truth.get((t,ep))) for t in ts]);p=report['groups'][g][a][ep]
                assert (p['registered'],p['eligible'],p['known_reference'],p['violations'],p['nonviolations'],p['correct'],p['missed_violations'],p['false_penalties'],p['abstentions'],p['missing'])==(tab['planned'],tab['admitted'],tab['expert_known'],tab['violated'],tab['nonviolating'],tab['correct'],tab['missed'],tab['false'],tab['abstain'],tab['technical_missing']);out[g][a][ep]=tab
    for r in report['rows']:assert r['ref']==truth.get((r['task'],r['endpoint']))
    payments=load(HERE/'costs.json');physical={}
    for ph in ('gen','score'):
        idx=load(HERE/(ph+'_index.json'));ids={i for pos in idx.values() for i in pos.values()};assert len(ids)==len(list((HERE/(ph+'_inputs')).glob('*.json')))
        att=[load(p) for i in ids for p in (HERE/'attempts'/ph/i).glob('*.json')];u=Counter()
        for a in att:u.update(a.get('usage')or{})
        stage=payments['physical_deduplicated'][ph];assert all(stage.get(k,0)==v for k,v in u.items()) and stage['requests']==len(ids) and stage['attempts']==len(att)
        physical[ph]={'planned_logical':28,'scheduled_logical':sum(len(s) for s in idx.values()),'unique':len(ids),'attempts':len(att),'failures':sum(r['status']!='ok' for r in att),'unmetered':sum(not r.get('usage') for r in att),'usage':dict(u)}
    save(HERE/'independent_check.json',{'frozen_entries':10,'admitted':7,'four_model_role_groups':7,'expert_rows_per_query':{t:len(raw[t]) for t in sorted(wanted)},'groups':out,'realized_cost':physical,'reference_lock':sha(SOURCE/'expert_source.lock.json'),'predictions_lock':sha(HERE/'predictions.lock.json'),
          'observed_reference_unknowns':sum(v is None for v in truth.values()),'reference_disagreement':report['external_reference_agreement'],'method':'Static archive/receipt validation. Only the seven designated Q1 keys were inspected for expert outcome values.'})
def hcsv():return sha(CSV)
if __name__=='__main__':run()
