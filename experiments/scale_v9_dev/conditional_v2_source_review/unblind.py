"""Join only after blind readings lock; all outcomes descriptive over the selected cells."""
import sys
sys.dont_write_bytecode=True
from select_blind import *
def result(v):
    if v in ('violated','satisfied','not_applicable'):return v=='violated'
    return None
def win(pred,ref,arms):
    if result(ref) is None:return 'unresolved_source'
    a,b=(pred[x] for x in arms)
    if a is None or b is None:return 'technical_missing'
    x,y=[(s=='violated')==result(ref) for s in (a,b)]
    return 'both' if x and y else 'neither' if not x and not y else arms[0] if x else arms[1]
def joined():
    lock=load(HERE/'reading.lock.json');assert sha(HERE/'blind_readings.json')==lock['readings_sha256']
    s=load(HERE/'selection.lock.json');assert sha(HERE/'crosswalk.json')==s['crosswalk_sha256']
    reads={r['id']:r for r in load(HERE/'blind_readings.json')['rows']}
    arms=[('candidate','coverage'),('coverage_structured','coverage'),('candidate','same_pair_generic'),
          ('candidate','coverage_structured'),('same_pair_generic','coverage')]
    records=[]
    for row in load(HERE/'crosswalk.json')['rows']:
        raw=row['sealed_field_state'];blind=reads[row['id']]['state']
        if raw=='unknown':raw=None
        assert raw in (None,'violated','satisfied','not_applicable')
        conflict=raw is not None and blind is not None and raw!=blind
        overall=None if conflict else raw if raw is not None else blind
        records.append(dict(row,source_read=blind,combined=overall,source_conflict=conflict,
                            judgments={s:{a+'_vs_'+b:win(row['arm_states'],label,(a,b)) for a,b in arms}
                                       for s,label in [('sealed_fields',raw),('blind',blind),('combined',overall)]}))
    summary={}
    for role in ('discordance','control'):
        group=[x for x in records if x['role']==role];summary[role]={}
        for form,vals in [('all',group),('pair_changed',[x for x in group if x['selector_changed']]),('pair_unchanged',[x for x in group if not x['selector_changed']])]:
            summary[role][form]={'n':len(vals),'source_conflicts':sum(r['source_conflict'] for r in vals),
                                 'sources':{s:dict(Counter(str(x[k]) for x in vals)) for s,k in [('blind','source_read'),('sealed_fields','sealed_field_state'),('combined','combined')]},
                                 'judgments':{s:{a+'_vs_'+b:dict(Counter(x['judgments'][s][a+'_vs_'+b] for x in vals))for a,b in arms}for s in ('sealed_fields','blind','combined')}}
    return {'scope':'Retrospective selected discordances and 4 controls; binary detection check only, no population performance estimate.',
            'summary':summary,'records':records,'technical_missing_population_pairs':load(HERE/'crosswalk.json')['actual_technical_missing_pairs']}
if __name__=='__main__':
    r=joined();write(HERE/'results.json',r);print('Review joined; discordances and controls',len(r['records']))
