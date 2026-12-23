"""Offline planning audit; whitelist only prior sources' locked rosters, summary statistics, and four old references."""
from collections import Counter,defaultdict
from hashlib import sha256
import json,math,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
V16=EXP/'scale_v16_dev/power'
sys.dont_write_bytecode=True
sys.path.insert(0,str(V16))
import power as historic

def h(f):return sha256(f.read_bytes()).hexdigest()
INPUTS={}
def read(f):
    INPUTS[str(f.relative_to(EXP))]=h(f)
    return json.loads(f.read_bytes())
def locked(p, lock, root, prefix=None):
    j=read(lock); rel=prefix or str(p.relative_to(root))
    assert h(p)==j.get('files',j)[rel], str(p)
    return read(p)
def bound(n):
    return -math.expm1(math.log(.05)/n) if n else None
def group(names,look):
    return dict(sorted(Counter(look[t] for t in names).items()))

def inventory():
    main=EXP/'scale_v24_dev/cross_source';lk=main/'registration.lock.json'
    # These are public catalog/projection metadata; neither source messages nor results are read.
    catalog=locked(EXP/'scale_v14_dev/goalshift_admission/catalog.json',lk,EXP)['eligible_structural_candidates']
    cat={r['task']:r['goal_sequence_sha256'] for r in catalog if r['domain']=='airline'}
    air_initial=locked(EXP/'scale_v14_dev/goalshift_admission/shortlist.json',EXP/'scale_v21_dev/airline_prospective/registration.lock.json',EXP)
    d0={r['task'] for r in air_initial['tasks']}; a0=set(air_initial['reserve_no_reference_review']);assert d0.isdisjoint(a0) and d0|a0==set(cat)
    ah=[('v14/v15',d0)]
    remain=a0
    for ver,folder,keep,l in [('v21','scale_v21_dev/airline_prospective','remaining_unopened_ids',EXP/'scale_v23_dev/airline_policy/registration.lock.json'),
                               ('v23','scale_v23_dev/airline_policy','remaining',lk),('v24','scale_v24_dev/cross_source/airline','remaining',lk)]:
        r=locked(EXP/folder/'roster.json',l,EXP);used={x['task'] for x in r['selected']}; left=set(r[keep])
        assert used.isdisjoint(left) and used|left==remain;ah.append((ver,used));remain=left
    prior=set(cat)-remain;unseen=set(cat[t] for t in remain)-set(cat[t] for t in prior)
    air={'registered_by_release':{k:sorted(v) for k,v in ah},'ids_remaining':sorted(remain),'remaining_count':len(remain),
         'remaining_proxy_histogram':group(remain,cat),'remaining_proxies_unseen_in_used':sorted(unseen),
         'available_proxy_count':len(group(remain,cat)),'all_53_proxy_count':len(set(cat.values())),
         'independent_families_certified':None,'opening_catalog_ids':len(cat),'starting_reserve_after_first_six':len(a0)}
    roles=locked(EXP/'scale_v15_dev/oro/role_roster.json',lk,EXP)
    o0=set(roles['preassigned_development_tasks']); left=set(roles['reserve_ids'])
    assert not(o0&left) and o0|left=={r['task'] for r in roles['tasks']}
    stages={'v15-v17':sorted(o0)}
    for ver,folder in [('v18','scale_v18_dev/oro_prospective'),('v24','scale_v24_dev/cross_source/shopping')]:
        r=locked(EXP/folder/'roster.json',lk,EXP);used={x['task'] for x in r['tasks']};nxt=set(r['untouched_reserve_ids'])
        assert not(used&nxt) and used|nxt==left;stages[ver]=sorted(used);left=nxt
    inv=EXP/'scale_v15_dev/oro/inventory.json'; oldp=read(V16/'power.json');assert h(inv)==oldp['inputs']['oro_metadata_inventory']
    faminfo=read(inv);f={x['task']:x['family'] for x in faminfo['rows'] if 'task' in x}
    if not f: f={x['task_id']:x['family'] for x in faminfo['rows']}
    oro={'initially_qualified':len(roles['tasks']),'starting_reserve_after_first_four':len(roles['reserve_ids']),
         'registered_by_release':stages,'ids_remaining':sorted(left),'remaining_count':len(left),'recorded_family_histogram':group(left,f),'independent_families_certified':None}
    d=EXP/'scale_v19_dev/travel_prospective'; inv=locked(EXP/'scale_v17_dev/source_candidate/audit.json',d/'registration.lock.json',EXP)
    register=locked(d/'roster.json',d/'registration.lock.json',EXP)
    travel={r['task']:r for r in inv['tasks']}; prior5={t for t in travel if t.partition('-')[0] in register['prior_content_tasks_excluded']}; prior8={r['task'] for r in register['tasks']}
    assert not(prior5&prior8) and len(prior5)==5 and len(prior8)==8
    broad=set(travel)-prior5-prior8
    strict={t for t in broad if travel[t]['qualified_8s2q_trial_heldout'] and travel[t]['common_prewriteread_all10']==1}
    assert register['eligible_metadata_count']==len(strict)+len(prior8)
    tags={t:r['title_prefix'] for t,r in travel.items()};source=EXP/'scale_v17_dev/source_candidate';srcplus=locked(source/'additional_sources.json',source/'additional_sources.lock.json',source)
    assert not srcplus['third_submission_verified'] and not srcplus['fourth_submission_verified']
    products={'already_structurally_inspected':len(travel),'registered_by_release':{'v17':sorted(prior5),'v19':sorted(prior8)},
              'all_unassigned_ids':sorted(broad),'unassigned_count':len(broad),'strict_same_v19_ids_remaining':sorted(strict),'remaining_count':len(strict),
              'shared_visible_anchor_counts':dict(Counter(travel[t]['common_prewriteread_all10'] for t in broad)),
              'strict_title_prefix_histogram':group(strict,tags),'all_unassigned_title_prefix_histogram':group(broad,tags),
              'strict_prefixes_absent_from_registered':sorted({tags[t] for t in strict}-{tags[t] for t in prior5|prior8}),
              'two_support_models_and_disjoint_third_query_model':0,'source_models':inv['counts']['models'],'independent_families_certified':None}
    return {'AgentChangeBench':air,'ORO':oro,'STATE_Travel':products}

def devref(folder):
    p=EXP/folder;lock=p/'reference.lock.json';j=read(lock)['files']
    rows=[]
    for rel,sh in j.items():
        filename=Path(rel);parts=filename.parts
        if 'reference' not in parts or not filename.name.startswith('part') or filename.suffix!='.json':continue
        path=(EXP.parent/rel if parts[0]=='experiments' else p/rel)
        assert h(path)==sh
        rows.extend(read(path)['rows'])
    keys={(r['task'],r['query'],r['endpoint']) for r in rows}
    assert len(keys)==len(rows) and rows
    def count(sub):
        tasks=set(r['task'] for r in sub)
        sats={r['task'] for r in sub if r['state']=='satisfied'};vios={r['task'] for r in sub if r['state']=='violated'}
        negold={r['task'] for r in sub if r['state'] in ('satisfied','not_applicable')}
        decisive=[r for r in sub if r['state']=='satisfied' and r['strength']=='direct']
        return dict(cells=len(sub),tasks=len(tasks),queries=len({(r['task'],r['query']) for r in sub}),states=dict(Counter(r['state'] for r in sub)),
                    tasks_with_satisfied=len(sats),tasks_with_violated=len(vios),tasks_with_both=len(sats&vios),
                    directly_satisfied_cells=len(decisive),tasks_with_direct_satisfied=len({r['task'] for r in decisive}),
                    old_satisfied_or_NA_tasks=len(negold))
    return dict(overall=count(rows),endpoints={s:count([r for r in rows if r['endpoint']==s]) for s in sorted({r['endpoint'] for r in rows})})

def main():
    meta=inventory();prev=locked(V16/'power.json',V16/'delivery.lock.json',V16)
    assert h(V16/'power.py')==read(V16/'delivery.lock.json')['files']['power.py']
    data=prev['historical_task_vectors'];points={r['task']:(r['miss_benefit'],r['false_harm']) for r in data};groups=defaultdict(list)
    for r in data:groups[r['family']].append(points[r['task']])
    dev={k:devref(f) for k,f in [('v18_ORO','scale_v18_dev/oro_prospective'),('v19_STATE_Travel','scale_v19_dev/travel_prospective'),('v21_AgentChange','scale_v21_dev/airline_prospective'),('v23_AgentChange','scale_v23_dev/airline_policy')]}
    sizes={k:r['remaining_count'] for k,r in meta.items()}
    strict=sum(sizes.values());liberal=strict+meta['STATE_Travel']['unassigned_count']-sizes['STATE_Travel']
    sim={}
    for name,n,f in [('airline_iid',sizes['AgentChangeBench'],None),('airline_12_proxies_if_independent',sizes['AgentChangeBench'],meta['AgentChangeBench']['available_proxy_count']),
                     ('shopping_iid',sizes['ORO'],None),('travel_iid',sizes['STATE_Travel'],None),('travel_7_prefixes_if_independent',sizes['STATE_Travel'],len(meta['STATE_Travel']['strict_title_prefix_histogram']))]:
        sim[name]=historic.bootstrap(n,f,points,groups)
    assert bound(148)>.02>=bound(149)
    allocs=[[30,30,30],[60,15,15],[75,10,5],[90,0,0]]
    output={'capacity':meta,'reference_audit':dev,'archived_v16_statistics':prev['observed'],
            'historic_v16_approx_sizing':prev['approx_sizing'],'v16_scenario_resample_at_current_capacity':sim,
            'simulation_scope':'All projected scenarios use complete published v11 task vectors in archived ascending ID order; clustered scenarios preserve paired endpoint/family nesting. Centered pivotal Monte Carlo approximations conditional on variance and discordance transferring. No reserve outcomes, prevalence estimates or genuine family independence inferred.',
            'independent_compliant_units_needed_for_zero_event_upper_2pp':149,
            'zero_events_one_sided_95':{str(n):bound(n) for n in sorted({5,10,12,15,20,24,27,30,33,60,75,90,148,149,strict,liberal})},
            'compliant_unit_availability_sensitivity':{str(y):math.ceil(149/y) for y in [.25,.5,.75,1.]},
            'nominal_three_domain_90':{'original_30_each_source': 'tool / code / web; the three source inventories here are all tool-use sources, not the other two domains',
                'tool_inventory_current_strict':strict,'tool_inventory_broad_if_travel_gate_relaxed':liberal,'unseen_families_proven_total':None,
                'hypothetical_allocations':[{'counts':dict(zip(['tool','code','web'],a)),'tool_strict_id_surplus_or_deficit':strict-a[0],
                        'zero_event_upper_if_every_assigned_unit_is_independent_and_compliant':dict(zip(['tool','code','web'],[bound(n) for n in a]))} for a in allocs]},
            'policy':'Keep prespecified decrease in missed violations >=5pp and two-sided 95% lower limit >0. Incremental false-penalty point estimate and one-sided 95% upper limit <=2pp. Conservative zero-event sensitivity concerns any newly added false penalty in an independent assessable task, measured as a binary event. It is not the distribution or required sample of every signed paired estimate.',
            'inputs':dict(sorted(INPUTS.items()))}
    result=HERE/'results.json';raw=(json.dumps(output,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    if '--write' in sys.argv:result.write_bytes(raw)
    assert result.read_bytes()==raw
    print('remaining IDs',sizes,'broad',liberal,'zero-event floor',149,'result',h(result))
    for name,z in sim.items():
        r=next(q for q in z['joint_gate_estimates'] if q['assumed_benefit']==.08 and q['assumed_harm']==0);print(name,round(r['joint_pass_ties_conservative'],3))
if __name__=='__main__':main()
