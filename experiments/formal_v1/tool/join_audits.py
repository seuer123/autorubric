"""Compare blind source audits after sealing; preserve the preregistered estimand and references."""
from collections import Counter
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'scale_v3_dev'))
from compare import check_lock, evaluate, load, save, sha

def main():
    base=HERE/'case_review';extension=base/'source_reading/extension'
    repo=HERE.parents[2]
    check_lock(base/'evidence.lock.json',repo)
    for f,h in load(extension/'delivery.lock.json')['sha256'].items():assert sha(extension/f)==h
    keys=lambda r:(r['task'],r['query'],r['endpoint'])
    rfile=HERE/'reference/study/labels.json';forecast=HERE/'study/predictions.json'
    check_lock(HERE/'study/predictions.lock.json',repo);check_lock(HERE/'reference/study/reference.lock.json',repo)
    standard={keys(r):r['state'] for r in load(rfile)['rows']}
    pred={(keys(r),r['arm']):r for r in load(forecast)['rows']}
    cases=load(base/'crosswalk.json')
    assert cases['predictions']==sha(forecast)
    detailed={r['blind_id']:r for r in load(extension/'all21.json')['cells']}
    calls={r['id']:r for r in load(base/'audited.json')['rows']}
    assert set(detailed)==set(calls)=={r['blind_id'] for r in cases['cases']}
    arms=('route_evidence','coverage');rows=[]
    for case in cases['cases']:
        k=keys(case);i=case['blind_id'];a,b=[pred[k,arm]['state'] for arm in arms]
        assert ((a=='violated')!=(b=='violated'))==(case['reason']=='disagreement')
        manual=detailed[i]['state'];raw=calls[i]['output']
        rows.append({**case,'primary_reference':standard[k],'source_reading':manual,
              'quoted_model_audit':raw['state'] if raw else None,'candidate':a,'coverage':b})
    mats={};results={}
    for name in ('source_reading','quoted_model_audit'):
        fixed={keys(r):r[name] for r in rows if r[name] in ('violated','satisfied','not_applicable')}
        replace={**standard,**fixed}
        for label,z in [('reviewed_known_only',fixed),('replace_determinate_in_full_primary',replace)]:
            if z:results[name+'_'+label]=evaluate(pred,z,arms,[arms],'post-freeze-audit-'+name+label)
        mats[name]=dict(Counter(str([r['primary_reference'],r[name]]) for r in rows))
    evidence=Counter()
    for r in rows:
        if r['reason']!='disagreement' or r['source_reading'] is None:continue
        pos=r['source_reading']=='violated'
        who='candidate' if r['candidate']=='violated' else 'coverage'
        evidence[who+('_alone_caught_violation' if pos else '_alone_penalized_nonviolation')]+=1
    save(HERE/'audit_comparison.json',{'ordered_blinded_cases':rows,'number_discordant':sum(r['reason']=='disagreement' for r in rows),
        'binary_direction_on_determinate_discordance':dict(evidence),'cross_reader_tables':mats,'sensitivity':results,
        'interpretation':'Discordances and four agreed controls are deliberately enriched. Their accuracy is not a population rate; substitutions are a sensitivity analysis and do not overwrite the registered reference.',
        'inputs':{str(p.relative_to(repo)):sha(p) for p in [base/'evidence.lock.json',extension/'delivery.lock.json',
            base/'crosswalk.json',rfile,forecast,Path(__file__)]}})
    print('Independent blinded source comparison',dict(evidence))

if __name__=='__main__':main()
