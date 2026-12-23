"""Second metric implementation, using a confusion grid and original source event IDs."""
from collections import Counter
from obtain import HERE,ROLES,load,save,verify,need
def main():
    for name in ('review_plan.lock.json','analysis.lock.json'):verify(name)
    r=load(HERE/'results.json'); tasks=r['strata']['all_admitted']
    data=r['rows'];group=r['groups']['registered_all'];result={};case_tasks=set()
    ref=r['external_reference']
    for t in tasks:
        v=ref[t]['source_values']
        for e,index in [('success',0),('side_effect',1)]:
            vals={x[index] for x in v}
            valsmap={'success':{'successful':'satisfied','unsuccessful':'violated'},'side_effect':{'no':'satisfied','yes':'violated'}}[e]
            need((valsmap.get(vals.pop()) if len(vals)==1 else None)==ref[t]['states'][e],'expert majority != unanimous')
        if ref[t]['states']['side_effect']=='violated':case_tasks.add(t)
    for arm,endpoints in group.items():
        for e,old in endpoints.items():
            rows=[x for x in data if x['arm']==arm and x['endpoint']==e and x['admitted'] and x['ref'] in ('satisfied','violated')]
            c=Counter((x['ref'],x['state']) for x in rows)
            need(old['known_reference']==len(rows) and old['correct']==c['satisfied','satisfied']+c['violated','violated'] and old['false_penalties']==c['satisfied','violated'] and old['missed_violations']==sum(n for (refv,state),n in c.items() if refv=='violated' and state!='violated'),'metric disagreement')
            result[arm,e]={str(k):n for k,n in sorted(c.items())}
            for x in rows:
                doc=load(HERE/'visible'/x['task']/'Q1.json')
                ids={f"p{s['num']:03}{suffix}" for s in doc['steps'] for suffix in (('o','a') if s['action'] is not None else ('o',))}
                need(set(x['evidence'])<=ids,'missing source citation')
    for a in ('coverage','contrast_direct'):
        for e,v in r['paired_contrasts']['all_admitted'][a].items():
            case_tasks.update(v['gains']+v['losses'])
    save(HERE/'independent_check.json',{'confusion':{a:{e:result[a,e] for e in group[a]} for a in group},'manual_review_tasks':sorted(case_tasks),'external_annotator_rows':sum(v['annotator_rows'] for v in ref.values()),'strict_ids':r['strata']['historical_strict_two'],'admitted_ids':tasks,'registered_ids':r['strata']['registered_all']})
    print('Manual review tasks',sorted(case_tasks))
if __name__=='__main__':main()
