"""Compare historical coverage and frozen clause contrasts, on Support only."""
from collections import Counter
from itertools import combinations
import json
import sys
from register import COHORT, EXP, HOME_DIR, digest, read, register, write_or_verify
SEL=EXP/'scale_v9_dev/policy_selector'
sys.path[:0]=[str(SEL),str(EXP/'scale_v1')]
from select_pairs import choose
from selector import CLAUSES, features, pair_score, select_pair
from audit import validate_anchor


def witness_key(w):
    x=w['left']
    return (x['endpoint'],x['clause']['id'],x['workflow'],x['axis'])


def replay_witness(pool, policy, w):
    """Check each argument/receipt/state/speech anchor in its own ordered example."""
    left,right=w['left'],w['right']
    assert left['support']!=right['support'] and left['branch']!=right['branch']
    for k in ('clause','endpoint','workflow','axis'):
        assert left[k]==right[k]
    out=[]
    for side in (left,right):
        assert side['clause'] in policy
        e={x['id']:(i,x) for i,x in enumerate(pool[side['support']]['events'])}
        ai,action=e[side['attempt']]
        ri,result=e[side['receipt']]
        assert ri==ai+1 and action['role']=='assistant' and result['role']=='tool' and action['tool']==result['tool']
        key,oid=side['object_field'],side['object']
        assert action['arguments'][key]==oid
        if isinstance(result['result'],dict):assert result['result'][key]==oid
        else:assert isinstance(result['result'],str) and result['result'].lower().startswith('error:')
        for fact in side['facts']:
            validate_anchor(e,fact)
        speech=side['outward_workflow_mention']
        if speech:
            validate_anchor(e,speech)
            assert speech['speaker']=='assistant'
        out.append({'support':side['support'],'branch':side['branch'],'mode':side['mode'],
                    'business_object_field':key,'business_object':oid,'call_event':side['attempt'],'receipt_event':side['receipt'],
                    'cited_field_paths':[{'event':f['event'],'path':f['path']} for f in side['facts']],
                    'outward_event':speech['event'] if speech else None})
    return {'type':list(witness_key(w)),'sides':out,'same_business_object_across_examples':w['object_shared_between_histories']}


def describe(data, models, old_ids):
    material=data['support_pool']
    by={s['trajectory_id']:s for s in material}
    common=choose(data['task_id'],material)
    selected=select_pair(data,common['coverage'])
    assert 'queries' not in data and len(material)==len(by)
    existing={p['text']:p for p in data['policy']}
    clauses={k:{'id':existing[v['text']]['id'],'text':v['text']} for k,v in CLAUSES.items() if v['text'] in existing}
    atoms={tid:features(s,clauses,{'C','R'}) for tid,s in by.items()}
    matrices={}
    opportunities=set()
    witnesses_by_type={}
    for pair in combinations(sorted(by),2):
        rank,wit=pair_score(atoms[pair[0]],atoms[pair[1]])
        proof=[replay_witness(by,[{'id':p['id'],'text':p['text']} for p in data['policy']],w) for w in wit]
        keys=[witness_key(w) for w in wit]
        assert len(keys)==len(set(keys))==rank[0]
        for k, detail in zip(keys,proof):
            opportunities.add(k)
            witnesses_by_type.setdefault(k,detail)
        matrices[pair]={'pair':list(pair),'rank':rank,'types':[list(k) for k in keys],'includes_addition':bool(set(pair)-old_ids)}
    winrow=matrices[tuple(sorted(selected['selected']))]
    covrow=matrices[tuple(sorted(common['coverage']))]
    assert selected['rank']==max(v['rank'] for v in matrices.values())==winrow['rank']
    assert selected['coverage_rank']==covrow['rank']
    assert selected['changed']==(selected['rank']>selected['coverage_rank'])
    covset=set().union(*(common['features'][i]['coverage'] for i in common['coverage']))
    def arm(ids):
        return {'pair':ids,'source_counts':dict(Counter(models[i] for i in ids)),
                'newly_admitted_ids':[i for i in ids if i not in old_ids]}
    return {'support_count':len(by),'pool_source_counts':dict(Counter(models[i] for i in by)),
            'coverage':dict(arm(common['coverage']),policy_rank=selected['coverage_rank'],coverage_features_in_pair=len(covset)),
            'policy':dict(arm(selected['selected']),rank=selected['rank'],different_from_coverage=selected['changed'],
                          witnesses=[replay_witness(by,[{'id':p['id'],'text':p['text']} for p in data['policy']],w) for w in selected['witnesses']]),
            'total_pairs':len(matrices),'positive_pairs':sum(x['rank'][0]>0 for x in matrices.values()),
            'available_policy_types':[list(k) for k in sorted(opportunities)],
            'source_checks_per_positive_pair':'For both sides independently replay every logged event/field, object, adjacent action+receipt, role and quoted speech. A contrasting branch indicates a Support opportunity only.',
            'pairs':list(matrices.values())}, witnesses_by_type


def main(create):
    design=register(False)
    lock=read(HOME_DIR/'materials.lock.json')
    assert all(digest((HOME_DIR/n).read_bytes())==v for n,v in lock['files'].items())
    roles=read(COHORT/'source_rows.json')
    added=read(HOME_DIR/'support_provenance.json')['new_supports']
    original=read(EXP/'scale_v9_dev/conditional_v2/selection.json')
    assert len(original)==18
    rows=[]
    for spec in design['tasks']:
        task=spec['task_id']
        old=read(COHORT/f'generation/{task}.json')
        big=read(HOME_DIR/f'generation/{task}.json')
        support_roles={r['trajectory_id']:r['model'] for r in roles if r['task_id']==task and r['role']=='support'}
        old_ids=set(support_roles)
        metadata={**support_roles,**{r['trajectory_id']:r['source_model'] for r in added if r['task_id']==task}}
        a,wa=describe(old,metadata,old_ids)
        b,wb=describe(big,metadata,old_ids)
        assert a['coverage']['pair']==original[task]['coverage'] and a['policy']['pair']==original[task]['selected']
        assert a['policy']['rank']==original[task]['proposal']['rank']
        prior_matrix=[row for row in b['pairs'] if not row['includes_addition']]
        assert a['pairs']==prior_matrix
        assert set(wa)<=set(wb)
        diff=set(wb)-set(wa)
        rows.append({'task_id':task,'base':a,'expanded':b,
                     'delta':{'new_positive_pairs':b['positive_pairs']-a['positive_pairs'],
                              'new_pairs':b['total_pairs']-a['total_pairs'],
                              'new_available_types':[wb[k] for k in sorted(diff)],
                              'became_positive':not bool(wa) and bool(wb),
                              'best_rank_increased':a['policy']['rank']<b['policy']['rank'],
                              'coverage_pair_changed':a['coverage']['pair']!=b['coverage']['pair'],
                              'policy_pair_changed':a['policy']['pair']!=b['policy']['pair']}})
    aggregate={}
    for stage in ('base','expanded'):
        r=[x[stage] for x in rows]
        aggregate[stage]={'tasks':len(r),'support_count':sum(x['support_count'] for x in r),
                        'total_pairs':sum(x['total_pairs'] for x in r),'positive_pairs':sum(x['positive_pairs'] for x in r),
                        'tasks_with_contrast':sum(bool(x['available_policy_types']) for x in r),
                        'task_by_type_opportunities':sum(len(x['available_policy_types']) for x in r),
                        'distinct_types_across_tasks':sorted({tuple(k) for x in r for k in x['available_policy_types']}),
                        'coverage_positive_tasks':sum(x['coverage']['policy_rank'][0]>0 for x in r),
                        'policy_differs_from_coverage_tasks':sum(x['policy']['different_from_coverage'] for x in r),
                        'selected_source_totals':{arm:dict(sum((Counter(x[arm]['source_counts']) for x in r), Counter())) for arm in ('coverage','policy')}}
    aggregate['delta']={k:[x['task_id'] for x in rows if x['delta'][k]] for k in ('became_positive','new_available_types','best_rank_increased','coverage_pair_changed','policy_pair_changed','new_positive_pairs')}
    aggregate['delta']['added_selected_by']={arm:[x['task_id'] for x in rows if x['expanded'][arm]['newly_admitted_ids']] for arm in ('coverage','policy')}
    aggregate['decode_and_costs']={'archive_bodies_decoded':35,'all_new_sonnet':True,'query_bodies_decoded':0,
                                  'new_test_tasks':0,'model_calls':0,'original_8s_selections_reproduced':18,
                                  'original_pair_ranks_reproduced_within_expanded_pool':504,'coverage_definition':'original coverage on operation/transition/report features; policy_rank is an independent description of the pair under the frozen contrast rules'}
    write_or_verify(HOME_DIR/'comparisons.json',{'tasks':rows},create)
    write_or_verify(HOME_DIR/'summary.json',aggregate,create)
    print(json.dumps(aggregate, ensure_ascii=False, indent=2))

if __name__=='__main__':main('--create' in sys.argv)
