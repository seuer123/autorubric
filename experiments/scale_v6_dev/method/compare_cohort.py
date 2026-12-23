"""Independently bind the historical two readings after the new predictions lock."""
from collections import Counter, defaultdict
from copy import deepcopy
import importlib.util
from pathlib import Path
import sys
from statistics import mean

HERE=Path(__file__).resolve().parent
V6=HERE.parent;EXP=V6.parent;REPO=EXP.parent
V3=EXP/'scale_v3_dev';BASE=V3/'next_cohort';V1=EXP/'scale_v1'
sys.path.insert(0,str(V3))
import compare
from compare import check_lock,evaluate,fresh_ref,grid,load,prediction,save,sha
from paired_analysis import counts,rates
formal=EXP/'formal_v1/tool/analyze.py'
s=importlib.util.spec_from_file_location('prespecified_interval',formal);u=importlib.util.module_from_spec(s);s.loader.exec_module(u)

def align():
    check_lock(V6/'protocol.lock.json',V6)
    for name in ('method','design','generation','evaluation_inputs','predictions'):
        check_lock(HERE/(name+'.lock.json'),REPO)
    check_lock(BASE/'materials.lock.json',BASE)
    ev,pol=grid(BASE/'scoring')
    spec=load(V6/'protocol.json')
    arms=spec['arms'];pred=prediction(HERE,ev,arms)
    old_binding=load(BASE/'analysis.json')['bindings']
    assert all(sha(BASE/name)==h for name,h in old_binding.items())
    compare.FRESH=BASE
    refs={k:fresh_ref(k,ev,pol) for k in ('primary','repeat')}
    refs['agreement']={k:v if refs['repeat'][k]==v else 'unknown' for k,v in refs['primary'].items()}
    tracefile=BASE/'trace_checks/evidence.lock.json';manifest=load(tracefile)
    assert all(sha(BASE/'trace_checks'/name)==h for name,h in manifest['artifacts'].items())
    assert all(sha(BASE/name)==h for name,h in manifest['inputs'].items())
    trace=load(BASE/'trace_checks/cells.json')['cells']
    direct={(r['task_id'],r['trajectory_id'],r['endpoint']):r['state'] for r in trace}
    assert len(ev)==len(direct)==72 and direct.keys()==refs['primary'].keys()
    return arms,spec['comparisons'],ev,pred,refs,direct

def pairpoint(pred,ref,pair,opt):
    a,b=pair;individual={}
    for arm in pair:
        by=defaultdict(list)
        for k,r in ref.items():
            state=pred[k,arm]['state']
            if state is None and r in ('violated','satisfied','not_applicable'):
                correct=(arm==a)==(opt=='best_candidate')
                state=(r if correct else ('satisfied' if r=='violated' else 'violated'))
            by[k[0]].append((state,r))
        individual[arm]={t:rates(counts(v))for t,v in by.items()}
    result={}
    for name,metric,sign in [('miss_reduction','miss_rate',-1),('extra_false_penalty','false_penalty_rate',1)]:
        values=[sign*(v[metric]-individual[b][t][metric])for t,v in individual[a].items() if v[metric] is not None]
        result[name]=mean(values) if values else None
    return result

def main():
    arms,pairs,ev,pred,refs,direct=align()
    primary=refs['primary'];selected=load(HERE/'selection.json');cost=load(HERE/'costs.json')
    fam={t['task_id']:t['family_id'] for t in load(BASE/'split.lock.json')['selection']}
    subsets={**refs,'C':{k:v for k,v in primary.items() if k[2]=='C'},'R':{k:v for k,v in primary.items() if k[2]=='R'},
             'applicable_only':{k:v for k,v in primary.items() if v in ('satisfied','violated')},
             'source_predicate_known':{k:v for k,v in direct.items()if v in ('satisfied','not_applicable','violated')}}
    result={};dedup={}
    for label,ref in subsets.items():
        ident=tuple(sorted(ref.items()))
        if ident not in dedup:dedup[ident]=evaluate(pred,ref,arms,pairs,'v6-historical-'+label)
        result[label]=dedup[ident]
    uncertainty={}
    for label in ('primary','C','R','source_predicate_known'):
        rec={}
        for name,vals in result[label]['contrasts'].items():
            rec[name]={m:u.uncertainty(v['task_differences'],fam,m=='extra_false_penalty') for m,v in vals.items()}
        uncertainty[label]=rec
    stability={};changes=[]
    for a,b in pairs:
        label=a+'_vs_'+b
        complete={t for t in fam if all(pred[k,arm]['state'] is not None for k in ev if k[0]==t for arm in (a,b))}
        ref={k:v for k,v in primary.items()if k[0] in complete}
        stability[label]={'tasks_with_both_complete':sorted(complete),'reference_grid_cells':len(ref),
                          'complete_pair_points':pairpoint(pred,ref,(a,b),'unchanged'),
                          'missing_best_for_candidate':pairpoint(pred,primary,(a,b),'best_candidate'),
                          'missing_worst_for_candidate':pairpoint(pred,primary,(a,b),'worst_candidate')}
        for k in sorted(ev):
            if pred[k,a]['state']!=pred[k,b]['state']:
                changes.append(dict(task=k[0],query=k[1],endpoint=k[2],pair=label,primary=primary[k],repeat=refs['repeat'][k],source_predicate=direct[k],
                                    first_state=pred[k,a]['state'],second_state=pred[k,b]['state'],first_events=pred[k,a]['source_event_ids'],second_events=pred[k,b]['source_event_ids']))
    pairs_by_task={}
    for t,r in selected.items():
        ps={'random':r['random'],'coverage':r['coverage'],'reconcile_direct':r['selection']['selected'],'reconcile_evidence':r['selection']['selected']}
        pairs_by_task[t]={'arm_pairs':ps,'distinct_selected_pairs':len({tuple(sorted(v)) for v in ps.values()})}
    rows=[dict(task=k[0],query=k[1],endpoint=k[2],primary=primary[k],repeat=refs['repeat'][k],source_predicate=direct[k],
               methods={a:{f:pred[k,a][f]for f in ('state','reason','source_event_ids','missing_reason')}for a in arms})for k in sorted(ev)]
    save(HERE/'joined.json',{'rows':rows})
    archived=load(BASE/'audit.json')
    outcome={'analyses':result,'formal_uncertainty':uncertainty,'complete_and_missing_bounds':stability,'selection_by_task':pairs_by_task,
             'reference':{'primary_states':dict(Counter(primary.values())),'repeat_states':dict(Counter(refs['repeat'].values())),
                          'reader_exact_agreement':sum(primary[k]==refs['repeat'][k] for k in ev),
                          'source_predicate_coverage':dict(Counter(str(v) for v in direct.values())),
                          'known_source_predicate_disagreements_with_primary':sum(v is not None and v!=primary[k] for k,v in direct.items())},
             'discordances':changes,'actual_costs':cost['per_phase'],'fixed_per_arm':cost['fixed_per_arm'],
             'source_reuse':{'distinct_cached_original_source_archives':len(archived['cache_bytes']),'cached_source_bytes':sum(archived['cache_bytes'].values()),
                'new_download_bytes':0,'original_generation_packet_bytes':sum((BASE/'generation'/(t+'.json')).stat().st_size for t in fam),
                'original_scoring_packet_bytes':sum((BASE/'scoring'/(t+'.json')).stat().st_size for t in fam)},
             'limits':'The 18 previously evaluated tasks are a diagnostic replay. The original two human-interface model readings share a lineage. Direct source predicates cover a subset. No formal advancement decision here.',
             'bindings':{str(p.relative_to(REPO)):sha(p)for p in [V6/'protocol.lock.json',HERE/'predictions.lock.json',HERE/'costs.json',HERE/'joined.json',HERE/'execution_audit.json',
                     BASE/'split.lock.json',BASE/'reference/primary/labels.json',BASE/'reference/repeat/labels.json',BASE/'analysis.json',BASE/'trace_checks/evidence.lock.json',V1/'paired_analysis.py',V3/'compare.py',formal,Path(__file__).resolve()]}}
    save(HERE/'comparison.json',outcome)
    print('Historical replay joined on 72 cells for all four arms and both source readings.')
if __name__=='__main__':main()
