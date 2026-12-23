"""Task/family/pair weighted Support-only audit. Never import a prediction or reference reader."""
from register import *
from project_extra import select_implementation
import importlib.util
from itertools import combinations
from statistics import mean
sys.path[:0]=[str(EXP/'scale_v9_dev/policy_selector'),str(EXP/'scale_v1')]
from select_pairs import choose
from selector import select_pair,CLAUSES,features,pair_score
spec=importlib.util.spec_from_file_location('support_witness_verify',EXP/'scale_v9_dev/policy_selector/audit.py')
anch=importlib.util.module_from_spec(spec);spec.loader.exec_module(anch)
original=select_implementation(PRIOR/'compare.py',{'witness_key','replay_witness','describe'},dict(
    Counter=Counter,combinations=combinations,choose=choose,select_pair=select_pair,CLAUSES=CLAUSES,features=features,pair_score=pair_score,validate_anchor=anch.validate_anchor))

def mix(models,a,b):
    return ' + '.join(sorted((models[a],models[b])))

def aggregate(rows,stage):
    rates=defaultdict(list);pr=defaultdict(list);summary=Counter();type_tasks=Counter();source=defaultdict(Counter)
    total_models=Counter();total_chosen=defaultdict(Counter)
    for r in rows:
        d=r[stage];n=d['total_pairs'];p=d['positive_pairs'];has=bool(p)
        summary.update({'tasks':1,'support_trajectories':d['support_count'],'unordered_pairs':n,'positive_pairs':p,'tasks_with_pair':int(has),
          'coverage_selects_positive':int(d['coverage']['policy_rank'][0]>0),'selector_strictly_changes':int(d['policy']['different_from_coverage'])})
        rates[r['family']].append(p/n);pr[r['family']].append(has)
        for ep in set(x[0] for x in d['available_policy_types']):type_tasks[ep]+=1
        for pair in d['pairs']:
            k=mix(r['source_models'],*pair['pair']);source[k]['pairs']+=1;source[k]['positive']+=bool(pair['types'])
        total_models.update(d['pool_source_counts'])
        for arm in ('policy','coverage'):total_chosen[arm].update(d[arm]['source_counts'])
    return {**summary,'registered_families':len(rates),'families_with_any_positive':sum(any(z) for z in pr.values()),
       'pair_weighted_positive_fraction':summary['positive_pairs']/summary['unordered_pairs'],
       'equal_task_mean_within_task_pair_fraction':mean(v for z in rates.values() for v in z),
       'equal_task_chance_at_least_one':summary['tasks_with_pair']/summary['tasks'],
       'equal_family_then_task_chance_at_least_one':mean(mean(v) for v in pr.values()),
       'equal_family_then_task_mean_pair_fraction':mean(mean(z) for z in rates.values()),'tasks_with_pair_by_endpoint':dict(type_tasks),
       'unique_types_across_tasks':sorted({tuple(k) for r in rows for k in r[stage]['available_policy_types']}),
       'pair_source_mix':{k:dict(v) for k,v in source.items()},'pool_source_totals':dict(total_models),
       'selected_sources':{k:dict(v) for k,v in total_chosen.items()}}

def run(create=False):
    design=read(OUT/'admission.lock.json');manifest=read(OUT/'materials.lock.json')['files']
    for n,v in manifest.items():assert h(OUT/n)==v
    roles=checked(FORMAL,'source_roles.json')['rows'];extra=read(OUT/'eligibility.json')['rows']
    rows=[];raw=[]
    for t in design['tasks']:
        alias=t['alias'];base=read(FORMAL/t['generation']['path'])
        assert h(FORMAL/t['generation']['path'])==t['generation']['sha256']
        orig={f"S{r['ordinal']:02}":r['model'] for r in roles if r['task_alias']==alias and r['role']=='support'}
        assert set(orig)=={o['trajectory_id'] for o in base['support_pool']}
        new={r['role']:r['model'] for r in extra if r.get('alias')==alias and r.get('admitted')}
        addition=read(OUT/'additions'/(alias+'.json'))
        expanded={**base,'support_pool':[*base['support_pool'],*addition['support_additions']]}
        models={**orig,**new}
        a,al=original.describe(base,orig,set(orig))
        b,bl=original.describe(expanded,models,set(orig))
        assert a['pairs']==[p for p in b['pairs'] if not p['includes_addition']] and set(al)<=set(bl)
        g={'task':t['task'],'alias':alias,'family':t['family'],'domain':t['domain'],'base':a,'expanded':b,
          'source_models':models,'delta':{'added_pairs':b['total_pairs']-a['total_pairs'],'added_positive_pairs':b['positive_pairs']-a['positive_pairs'],
          'gained_first_positive':bool(bl) and not al,'added_condition_types':[bl[k] for k in sorted(set(bl)-set(al))],
          'selector_changed_after_expansion':a['policy']['pair']!=b['policy']['pair'],'coverage_changed_after_expansion':a['coverage']['pair']!=b['coverage']['pair']}}
        rows.append(g)
    stats={}
    for scope,gp in [('all',rows),*[(domain,[r for r in rows if r['domain']==domain]) for domain in sorted({r['domain'] for r in rows})]]:
        stats[scope]={k:aggregate(gp,k) for k in ('base','expanded')}
        stats[scope]['delta']={k:sum((r['delta'][k] for r in gp)) for k in ('added_pairs','added_positive_pairs','gained_first_positive','selector_changed_after_expansion','coverage_changed_after_expansion')}
        stats[scope]['delta']['gained_first_task_ids']=[r['task'] for r in gp if r['delta']['gained_first_positive']]
        stats[scope]['delta']['tasks_with_new_condition_type']=[r['task'] for r in gp if r['delta']['added_condition_types']]
        stats[scope]['delta']['new_pairs_type_counts']=dict(Counter(str(tuple(x)) for r in gp for p in r['expanded']['pairs'] if p['includes_addition'] for x in p['types']))
        add_by_source=defaultdict(Counter)
        for r in gp:
            for p in r['expanded']['pairs']:
                if p['includes_addition']:
                    k=mix(r['source_models'],*p['pair']);add_by_source[k].update({'pairs':1,'positive':bool(p['types'])})
        stats[scope]['delta']['new_pair_source_mixes']={k:dict(v) for k,v in add_by_source.items()}
    prior=read(PRIOR/'summary.json')
    prior_hashes=read(PRIOR/'delivery.lock.json')['files']
    assert any(v==h(PRIOR/'summary.json') for v in prior_hashes.values())
    write(OUT/'paired_opportunities.json',{'tasks':rows},create)
    write(OUT/'summary.json',{'formal_reanalysis':stats,'old18_separate_frozen_comparison':{s:{k:prior[s][k] for k in ('tasks','support_count','total_pairs','positive_pairs','tasks_with_contrast','policy_differs_from_coverage_tasks')} for s in ('base','expanded')},
      'old18_reference':str((PRIOR/'summary.json').relative_to(REPO)),'old18_reference_sha256':h(PRIOR/'summary.json'),'archive_downloads':0,'model_calls':0,'new_outcome_cells':0,'query_bodies_opened':0,'reference_label_values_opened':0,
      'weights':'All required archived tasks remain. Pair-weighted ratios can overrepresent tasks with more pairs. Family then task weights each of the 23 original families equally, then each task within its family equally. A single case with many correlated positive pairs still contributes at most one to task coverage.'},create)
    print(json.dumps(stats['all'],ensure_ascii=False))
if __name__=='__main__':run('--create' in sys.argv)
