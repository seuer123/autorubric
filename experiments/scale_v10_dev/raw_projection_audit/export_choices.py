"""Replay exact selected-pair anchors for all four selectors. No tests or foreign tasks are loaded."""
from coverage import original,CLAUSES,features,pair_score,choose
from register import *
from selected_api import canon

def export(create=False):
    census=read(OUT/'paired_opportunities.json')['tasks'];d=read(OUT/'admission.lock.json')
    reg={t['alias']:t for t in d['tasks']}
    hist=FORMAL.parent/'study';dl=read(hist/'design.lock.json')['files'];sel=hist/'selection.json'
    assert dl[str(sel.relative_to(REPO))]==h(sel)
    historic=read(sel)
    out=[];tot=Counter()
    for t in census:
        alias=t['alias'];gid=reg[alias]['generation'];material=read(FORMAL/gid['path'])
        delta=OUT/'additions'/(alias+'.json');b=read(delta)
        assert b['base_generation_sha256']==h(FORMAL/gid['path'])==gid['sha256']
        arms={};policy={p['text']:p for p in material['policy']}
        clauses={k:{'id':policy[v['text']]['id'],'text':v['text']} for k,v in CLAUSES.items() if v['text'] in policy}
        for stage,label in [('base','original'),('expanded','expanded')]:
            side=t[stage]
            pool={s['trajectory_id']:s for s in material['support_pool']+(b['support_additions'] if stage=='expanded' else [])}
            feats={i:features(s,clauses,{'C','R'}) for i,s in pool.items()}
            assert choose(t['task'],list(pool.values()))['coverage']==side['coverage']['pair']
            for arm in ('coverage','policy'):
                key=label+'_'+arm
                pair=side[arm]['pair'];rank,wit=pair_score(*(feats[i] for i in sorted(pair)))
                checks=[original.replay_witness(pool,[{'id':v['id'],'text':v['text']} for v in material['policy']],w) for w in wit]
                assert rank==side[arm]['rank' if arm=='policy' else 'policy_rank']
                hashes=[sha(canon(pool[x])) for x in pair]
                rule='maximum_strictly_above_within_pool_coverage' if arm=='policy' and side['policy']['different_from_coverage'] else ('exact_within_pool_coverage_fallback' if arm=='policy' else 'coverage_control')
                fallback=(pair==side['coverage']['pair']) if arm=='policy' else None
                if arm=='policy':assert fallback==(not side['policy']['different_from_coverage'])
                if key=='original_coverage':assert historic[alias]['coverage']==pair
                arms[key]={'ordered_pair':pair,'k':len(pair),'pool_count':len(pool),'projection_sha256':hashes,'source_models':[t['source_models'][i] for i in pair],
                    'ordered_content_id':sha(canon([alias,hashes])),'criterion':rule,'fallback_to_coverage_of_this_pool':fallback,
                    'equals_original_published_coverage':pair==historic[alias]['coverage'],'rank':rank,
                    'source_policy_ids':[w['left']['clause']['id'] for w in wit],'anchored_witnesses':wit,
                    'independently_replayed_evidence':checks,'unobserved_witness_interpretation':None if wit else 'This selected pair did not supply a contrast under the fixed local predicates. No event declared to witness an absent contrast.'}
                assert len(pair)==2 and len(set(pair))==2
                tot[key+'_positive']+=bool(wit)
                if fallback:tot[key+'_fallback']+=1
        out.append({'task':t['task'],'alias':alias,'family':t['family'],'generation':gid,
              'delta':{'path':str(delta.relative_to(OUT)),'sha256':h(delta)},'base_had_any':bool(t['base']['positive_pairs']),
              'expanded_has_any':bool(t['expanded']['positive_pairs']),'first_contrast_after_expansion':t['delta']['gained_first_positive'],'arms':arms})
    write(OUT/'selected_pairs.json',{'tasks':out,'counts':dict(tot),'select_k':2,
        'historical_original_coverage_identity':h(sel),'same_ordered_content_id_means_same_two_public_records_in_same_order':True,
        'fields':'All anchored_witnesses contain actual policy, separate source-object IDs, branch, call and result IDs, observed field values/paths and any outward event. This annotation is evidence for offline audit only; load_selected returns the actual two full visible records and common context without selectors or witness metadata.'},create)
    names=['selected_api.py','selected_pairs.json','paired_opportunities.json','materials.lock.json','admission.lock.json','export_choices.py']
    write(OUT/'selected_api.lock.json',{'files':{n:h(OUT/n) for n in names}},create)
    from selected_api import load_selected
    for t in out:
        for arm in t['arms']:
            p=load_selected(t['task'],arm);assert len(p['support'])==2 and set(p)=={'objective','policy','endpoints','support'}
    print(sha((OUT/'selected_api.lock.json').read_bytes()),tot)
if __name__=='__main__':export('--create' in sys.argv)
