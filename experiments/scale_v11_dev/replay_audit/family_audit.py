"""Recheck frozen family-cluster and task resampling for the primary aligned comparison only."""
from preflight import *
from compare_rows import percentile
from statistics import mean
from collections import defaultdict
import random
def run():
    if not (NEW/'analysis.lock.json').exists():raise SystemExit('Awaiting sealed analysis.')
    verify(NEW/'analysis.lock.json',REPO);d=read(OUT/'independent_statistics.json')
    pub=read(NEW/'results.json')['aligned_uncertainty']
    families={r['task_alias']:r['family'] for r in read(MAT/'role_index.json')['tasks']};blocks=sorted(set(families.values()))
    assert len(blocks)==23 and len(families)==47
    verified={}
    for m,arr in d['stages']['aligned']['consensus']['contrasts']['route_evidence_vs_coverage'].items():
        by=arr['differences'];vals=list(by.values());gp=defaultdict(list)
        for task,f in families.items():
            if task in by:gp[f].append(by[task])
        extra={'equal_task_point':arr['point'],'equal_eligible_family_point':mean(mean(x) for x in gp.values()) if gp else None,'eligible_families':len(gp)}
        for unit in ('task','family'):
            rng=random.Random('formal-v1-paired-'+unit+str(m=='extra_false_penalty'));draws=[]
            for _ in range(5000):
                x=rng.choices(vals,k=len(vals)) if unit=='task' else [a for f in rng.choices(blocks,k=len(blocks)) for a in gp[f]]
                if x:draws.append(mean(x))
            draws.sort();z=pub[m][unit]
            assert z['resamples']==len(draws) and z['interval95']==[percentile(draws,q) for q in (.025,.975)] and z['upper_one_sided95']==percentile(draws,.95)
            extra[unit]={'interval95':z['interval95'],'upper_one_sided95':z['upper_one_sided95'],'nondegenerate':z['nondegenerate']}
        verified[m]=extra
    save('family_reconstruction.json',{'metrics':verified,'point_population':'Published block bootstrap resamples all 23 families while averaging the sampled eligible tasks; a separately labelled family-equal point is supplied. Neither constitutes new-family testing.'})
if __name__=='__main__':run()
