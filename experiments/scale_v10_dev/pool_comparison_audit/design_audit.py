"""Design-only mode does not open incoming Query histories, judgments, rubrics or references."""
from common import *
from collections import Counter
import random
def build():
    old=read(SRC/'paired_opportunities.json')['tasks'];chosen=read(SRC/'selected_pairs.json')['tasks']
    reg={t['alias']:t for t in read(SRC/'admission.lock.json')['tasks']};occ={t['alias']:t for t in chosen}
    assert len(old)==len(reg)==len(chosen)==47
    def sample(key_fun):
        def get(name,fn,k):return sorted([t for t in old if fn(t)],key=lambda t:key_fun(name,t['task']))[:k]
        fresh=[t for t in old if not t['base']['positive_pairs'] and t['expanded']['positive_pairs']]
        steady=get('already_observable',lambda t:t['domain']=='retail' and t['base']['positive_pairs'] and t['expanded']['positive_pairs'],3)
        un=[]
        for d,k in [('retail',1),('airline',2)]:un+=get('unobserved-'+d,lambda t:t['domain']==d and not t['expanded']['positive_pairs'],k)
        return [{k:t[k] for k in ('task','alias','family','domain')}|{'group':g} for g,s in [('new_observable',fresh),('already_observable',steady),('no_observed_contrast',un)] for t in s]
    roster=sample(lambda g,t:key(['pool-crossover-v1',g,t]))
    plain=sample(lambda g,t:sha(f'pool-crossover-v1|{g}|{t}'.encode()))
    assert roster==read(RUN/'roster.json') and len(set(r['task'] for r in roster))==9
    get=lambda p,n:source(p,[n])[0]
    generic=get(EXP/'scale_v1/run_study.py','GEN')+' '+get(EXP/'scale_v2_dev/run.py','BASELINE_TEXT')
    suff=get(RUN/'run.py','SUFFIX')
    scope=source(EXP/'scale_v10_dev/scope_crossover/run.py',['SUFFIX'])[0]
    assert suff==scope
    design=read(RUN/'selection.json');gi=read(RUN/'gen_index.json')
    assert set(gi)==set(design)=={t['alias'] for t in roster}
    material={};c=Counter();roles={z['task_alias']:[] for z in read(FORM/'source_roles.json')['rows']}
    for z in read(FORM/'source_roles.json')['rows']:roles[z['task_alias']].append(z)
    catalog={x['task_alias']:x for x in read(FORM/'role_index.json')['tasks']}
    for z in roster:
        t=z['alias'];r=reg[t];cmeta=catalog[t];sg=r['generation'];assert h(FORM/sg['path'])==sg['sha256']
        d=read(FORM/sg['path']);extra=read(SRC/occ[t]['delta']['path']);assert extra['base_generation_sha256']==sg['sha256']
        assert 'queries' not in d and 'query' not in extra
        fixedq=[x for x in roles[t] if x['role']=='query'];semp=[x for x in roles[t] if x['role']=='support'];assert len(fixedq)==2 and {x['model'] for x in fixedq}=={'gpt-4o','sonnet-35-new'}
        incl=[*d['support_pool'],*extra['support_additions']];by={s['trajectory_id']:s for s in incl};assert list(by)==[f'S{i:02}' for i in range(1,11)] and len(packed(incl).encode())<=2_000_000
        assert {x['trial'] for x in fixedq}.isdisjoint({x['trial'] for x in semp+r['registered_remaining']})
        common={k:d[k] for k in ('objective','policy','endpoints')};common['endpoints']={**d['endpoints'],'R':d['endpoints']['R']+suff}
        ids={};hashes={}
        for a in ARMS:
            if a=='expanded_random':
                seed=int.from_bytes(hashlib.sha256(('scale-v1:'+z['task']).encode()).digest()[:4],'big')
                pair=sorted(random.Random(seed).sample(sorted(by),2))
            else:
                pair=occ[t]['arms'][a.replace('base_','original_')]['ordered_pair']
            assert pair==design[t][a] and len(set(pair))==2
            selected=[display(by[i],'example_'+str(j))[0] for j,i in enumerate(pair,1)]
            p=dict(instruction=generic,input=common,support=selected)
            hgen=checked_input('gen',p);assert hgen==gi[t][a]
            ids[a]=pair;hashes[a]=hgen;c[hgen]+=1
        for a in ARMS:
            for b in ARMS:assert (ids[a]==ids[b])==(hashes[a]==hashes[b])
        material[t]={'context':common,'row':z,'source_ref_meta':cmeta['reference'],'ordered_pairs':ids,'gen_hash':hashes}
    artifact={k:{'group':v['row']['group'],'task':v['row']['task'],'source_orders':v['ordered_pairs'],'expected_gen_hashes':v['gen_hash'],
       'common_context_hash':key(v['context']),'independent_query_sha256_only':{r['blind_query_alias']:r['sha256'] for r in v['source_ref_meta']}} for k,v in material.items()}
    save('support_reconstruction.json',{'source_method':h(RUN/'method.lock.json'),'source_design':h(RUN/'design.lock.json'),'predicted_before_outcomes':True,
        'tasks':artifact,'unique_generator_inputs':len(c),'logical_generator_positions':sum(c.values()),
        'roster_key_actual':'SHA256 of minified UTF8 JSON array ["pool-crossover-v1",stratum,source ID]','roster_literal_pipes_matches':plain==roster,
        'alternate_literal_pipe_assignments_for_clarification_only':[r['task'] for r in plain],'actual_locked_assignments':[r['task'] for r in roster],
        'wording':'The registered protocol text uses pipes to describe seed components. The simultaneously frozen executable samples using canonical JSON array serialization. The lock and primary analysis use the latter consistently. Qualification matters to exact reimplementation, not selection based on judgments.'})
    return material
if __name__=='__main__':
    v=build();print('reconstructed',sum(len(z['ordered_pairs']) for z in v.values()),'positions',len(set(h for m in v.values() for h in m['gen_hash'].values())),'unique')
