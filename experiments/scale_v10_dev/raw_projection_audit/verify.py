"""Independently count output, check archive/lock links, batch resource measures, pair incidence and source isolation."""
from register import *
from selected_api import canon,load_selected
from itertools import combinations
from statistics import mean
import math

def verify(create=False):
    locks=['materials.lock.json','selected_api.lock.json']
    for n in locks:
        for p,v in read(OUT/n)['files'].items():assert h(OUT/p)==v
    resources=Counter();masks=Counter();patterns={'source_model':re.compile(b'gpt-4o|sonnet-35-new',re.I),'open_reasoning':re.compile(rb'<(?:antml:)?(?:thinking|reasoning)[\s>]',re.I),
        'email_address':re.compile(rb'\b[\w.+-]+@[\w.-]+\.\w+'), 'payment_token_prefix':re.compile(rb'\b(?:credit_card|gift_card|travel_certificate|certificate|paypal|debit_card)_[A-Za-z0-9._-]+',re.I)}
    stats=read(OUT/'summary.json')['formal_reanalysis']
    trows=read(OUT/'selected_pairs.json')['tasks'];mat={r['task']:r for r in read(OUT/'paired_opportunities.json')['tasks']}
    src=read(OUT/'eligibility.json')['rows'];meta=read(OUT/'admission.lock.json')
    roster={r['task']:r for r in meta['tasks']};new={(r.get('alias'),r.get('role')):r for r in src if r.get('admitted')}
    assert len(roster)==len(trows)==len(mat)==47 and len(src)==len(new)==94 and len({r['family'] for r in trows})==23
    old_18=checked(COHORT,'candidate_runs.json')
    old_formal=checked(FORMAL,'source_roles.json')['rows']
    assert len({r['record_sha256'] for r in src}|{r['source_record_sha256'] for r in old_formal}|{r['native_sha256'] for r in old_18})==94+470+216
    assert len({r['visible_sha256'] for r in src}|{r['visible_source_sha256'] for r in old_formal}|{r['visible_sha256'] for r in old_18})==94+470+216
    assert len({r['neutral_sha256'] for r in src}|{r['neutral_visible_sha256'] for r in old_formal})==94+470
    with_pos=defaultdict(set);pfam=defaultdict(set);families=defaultdict(list)
    for t in trows:
        name=t['task'];alias=t['alias'];reg=roster[name];p=OUT/t['delta']['path'];b=p.read_bytes()
        for k,pat in patterns.items():masks[k]+=len(pat.findall(b))
        resources['bytes_of_additional_material']+=len(b);supp=read(p)['support_additions']
        assert 'query' not in read(p) and len(supp)==2
        old=read(FORMAL/t['generation']['path'])['support_pool'];assert {s['trajectory_id'] for s in supp}.isdisjoint({s['trajectory_id'] for s in old})
        for s in supp:
            r=new[alias,s['trajectory_id']]
            assert r['model']=='sonnet-35-new' and not set(reg['existing_query_trials'])&{r['trial']} and r['role_projection_sha256']==sha(canon(s))
            ids=[e['id'] for e in s['events']];assert len(ids)==len(set(ids))
            for e in s['events']:
                assert e['role'] in ('assistant','user','tool') and set(e)<={'role','id','arguments','tool','text','result'}
                if e.get('tool')=='think':assert e.get('arguments')=={'content':'[private reasoning omitted]'} if e['role']=='assistant' else e['result']=='[private reasoning omitted]'
            resources['actual_support_events']+=len(ids)
        for stage,pool in [('base',old),('expanded',old+supp)]:
            rows=mat[name][stage]['pairs'];allp={tuple(sorted(pair)) for pair in combinations([s['trajectory_id'] for s in pool],2)}
            assert set(tuple(x['pair']) for x in rows)==allp and len(rows)==math.comb(len(pool),2)
            positive=sum(bool(x['types']) for x in rows)
            assert positive==mat[name][stage]['positive_pairs']
            resources[stage+'_pairs']+=len(rows);resources[stage+'_positive_pairs']+=positive
            if positive:with_pos[stage].add(name);pfam[stage].add(t['family'])
            families[stage,t['family']].append(int(bool(positive)))
        for arm,r in t['arms'].items():
            ctx=load_selected(alias,arm);ss=ctx['support'];assert r['ordered_pair']==[s['trajectory_id'] for s in ss] and r['k']==len(ss)==2
            assert r['ordered_content_id']==sha(canon([alias,[sha(canon(s)) for s in ss]]))
            assert len(r['anchored_witnesses'])==len(r['independently_replayed_evidence'])==r['rank'][0]
            resources['validated_selected_positions']+=1
    assert all(x==0 for x in masks.values()),dict(masks)
    for st in ('base','expanded'):
        v=stats['all'][st]
        assert v['families_with_any_positive']==len(pfam[st]) and v['tasks_with_pair']==len(with_pos[st])
        assert abs(v['equal_family_then_task_chance_at_least_one']-mean(mean(xs) for (phase,f),xs in families.items() if phase==st))<1e-12
        assert (v['positive_pairs'],v['unordered_pairs'])==(resources[st+'_positive_pairs'],resources[st+'_pairs'])
    assert with_pos['expanded']-with_pos['base']==set(stats['all']['delta']['gained_first_task_ids'])
    result={'projection_checks':dict(resources),'implementation_sensitive_pattern_hits':dict(masks),'unique_native_records_all_in_scope65':780,
            'unique_source_visible_hashes_all_in_scope65':780,'unique_formal_scope_reasoning_scrubbed_hashes':564,'existing_output_references_opened':False,
            'held_trial_and_alias_identity_rechecked':True,'policy_pair_source_anchors_checked':True,
            'rank0_boundary':'No evidence pair under these fixed predicates is different from evidence of no real task variation.'}
    write(OUT/'independent_checks.json',result,create)
    files=[p for p in OUT.iterdir() if p.is_file() and p.name!='delivery.lock.json']
    write(OUT/'delivery.lock.json',{'files':{str(p.relative_to(OUT)):h(p) for p in sorted(files)},
       'incremental_material_files_indirectly_bound_via_materials_lock':47,'prior18_reruns':0,'new_reference_or_model_calls':0},create)
    return h(OUT/'delivery.lock.json')
if __name__=='__main__':print(verify('--create' in sys.argv))
