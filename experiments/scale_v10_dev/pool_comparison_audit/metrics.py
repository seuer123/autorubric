from common import *
from joined import jobs,labels
from statistics import mean
import math,random
NEG={'satisfied','not_applicable'}
def counts(cells):
    n=len(cells)
    return dict(cells=n,positives=sum(r=='violated' for _,r in cells),nonviolations=sum(r in NEG for _,r in cells),
     misses=sum(r=='violated' and p!='violated' for p,r in cells),false_penalties=sum(r in NEG and p=='violated' for p,r in cells),
     known_reference_exact=sum(p==r and r in NEG|{'violated'} for p,r in cells),reference_unknown=sum(r=='unknown' for p,r in cells),
     reference_missing=sum(r is None for p,r in cells),predicted_na=sum(p=='not_applicable' for p,r in cells),
     predicted_unknown=sum(p=='unknown' for p,r in cells),predicted_missing=sum(p is None for p,r in cells),completed=sum(p is not None for p,r in cells))
def interval(vals,seed):
    if len(vals)<2:return None
    if len(set(vals))==1:return [vals[0],vals[0]]
    rng=random.Random(hashlib.sha256(seed.encode()).digest());n=len(vals)
    draws=sorted(sum(rng.choices(vals,k=n))/n for _ in range(5000))
    def q(p):
        x=(len(draws)-1)*p;l=math.floor(x);u=math.ceil(x);return draws[l]+(x-l)*(draws[u]-draws[l])
    return [q(.025),q(.975)]
def calc(keys,truth,pred,tasks,si,grp,ep):
    aliases=sorted({k[0] for k in keys})
    groups={};arms={}
    for a in ARMS:
        def row(k):return (pred[*k,a]['state'],truth[k])
        groups[a]={t:counts([row(k) for k in keys if k[0]==t]) for t in aliases}
        arms[a]=counts([row(k) for k in keys])
    out={}
    for a,b in PAIRS:
        z={'tasks':len(aliases),'cells':len(keys),'ordered_pair_diff_tasks':0,'different_gen_inputs_tasks':0,'different_score_inputs_queries':0,
           'four_state_disagreements':0,'four_state_changes_on_distinct_score_inputs':0,'binary_violation_disagreements':0,
           'missing_on_either_cell':0,'transitions':Counter(),'known_reference_binary_changes':Counter(),'changed_cells':[]}
        for t in aliases:
            z['ordered_pair_diff_tasks']+=tasks[t]['ordered_pairs'][a]!=tasks[t]['ordered_pairs'][b]
            z['different_gen_inputs_tasks']+=tasks[t]['gen_hash'][a]!=tasks[t]['gen_hash'][b]
        for t,q in set(k[:2] for k in keys):z['different_score_inputs_queries']+=si[t,q,a]['score_id']!=si[t,q,b]['score_id']
        for k in keys:
            x,y=pred[*k,a],pred[*k,b];u,v=x['state'],y['state'];r=truth[k]
            z['missing_on_either_cell']+=u is None or v is None
            if u!=v:
                z['four_state_disagreements']+=1;z['transitions'][str(v)+' -> '+str(u)]+=1
                z['four_state_changes_on_distinct_score_inputs']+=x['score_id']!=y['score_id']
                z['changed_cells'].append({'task':k[0],'query':k[1],'endpoint':k[2],'left':u,'right':v,'reference':r})
                if (u=='violated')!=(v=='violated'):
                    z['binary_violation_disagreements']+=1
                    if r=='violated':sign='catch' if u=='violated' else 'lose'
                    elif r in NEG:sign='add_false' if u=='violated' else 'avoid_false'
                    else:sign='reference_unresolved'
                    z['known_reference_binary_changes'][sign]+=1
        for metric,rate_name,n,d,sign in [('miss_reduction','miss_rate','misses','positives',-1),('extra_false_penalty','false_penalty_rate','false_penalties','nonviolations',1)]:
            vv=[sign*(groups[a][t][n]/groups[a][t][d]-groups[b][t][n]/groups[b][t][d]) for t in aliases if groups[a][t][d]]
            z[metric]={'paired_tasks':len(vv),'point':mean(vv) if vv else None,'interval95':interval(vv,'v3-support-pool-design-'+grp+ep+'-'+rate_name)}
        out[a+'_vs_'+b]=z
    return {'arms':arms,'by_task':groups,'contrasts':out}
def analyze():
    tasks,pred,events,si=jobs();ref=labels(tasks,events);truth={k:r['state'] for k,r in ref.items()}
    public=read(RUN/'results.json');views={}
    strata=['all','new_observable','already_observable','no_observed_contrast','pooled_controls']
    for g in strata:
        filt={t for t,i in tasks.items() if g=='all' or i['row']['group']==g or (g=='pooled_controls' and i['row']['group']!='new_observable')}
        views[g]={}
        for ep in ('C','R','both'):
            keys=sorted(k for k in ref if k[0] in filt and (ep=='both' or k[2]==ep))
            calc0=calc(keys,truth,pred,tasks,si,g,ep);views[g][ep]=calc0
            if g=='pooled_controls':continue
            pub=public['groups'][g][ep]
            for a in ARMS:assert pub['arms'][a]['counts']==calc0['arms'][a] and pub['arms'][a]['by_task']==calc0['by_task'][a]
            for ab,r in calc0['contrasts'].items():
                for m in ('miss_reduction','extra_false_penalty'):
                    assert all(r[m][field]==pub['contrasts'][ab][m][field] for field in ('point','interval95','paired_tasks'))
    evid=[];reader=Counter()
    for k in sorted(ref):
        z=ref[k];fs=z['reader_states'].get('first');ss=z['reader_states'].get('second')
        if fs!=ss:reader[k[2]]+=1
        rows={a:pred[*k,a] for a in ARMS}
        if len({r['state'] for r in rows.values()})>1:
            event_ids=sorted(set().union(*(set(r['source_event_ids']) for r in rows.values())))
            evid.append({'task':tasks[k[0]]['row']['task'],'alias':k[0],'group':tasks[k[0]]['row']['group'],'query':k[1],'endpoint':k[2],
               'independent_reference':z,'predictions':{a:{f:r[f] for f in ('state','missing_reason','reason','source_event_ids','score_id')} for a,r in rows.items()},
               'cited_source_digests':{i:key(events[k[:2]][i]) for i in event_ids},
               'query_path':next(meta['path'] for meta in tasks[k[0]]['source_ref_meta'] if meta['blind_query_alias']==k[1])})
    save('contrasts.json',{'views':views,'first_second_state_disagreement':dict(reader),'historical_reference_distribution_by_stratum':{g:dict(Counter(r['state'] for k,r in ref.items() if g=='all' or tasks[k[0]]['row']['group']==g)) for g in strata if g!='pooled_controls'},
       'recomputed_published_counts_and_intervals':True,'all_four_state_and_binary_transitions_preserved':True,
       'small_sample_boundary':'Repeat model draws can differ whenever a real packet changes; this experiment has only one validated response per unique packet. Reused identical hashes have no independent draws. The three newly observable mechanisms belong to preselected published cases.'})
    save('individual_disagreements.json',{'rows':evid,'cells_with_any_pairwise_state_disagreement':len(evid),'frozen_reference_sha256_hash_only':h(REF/'reference.lock.json')})
    return tasks,ref,views
if __name__=='__main__':
    tasks,ref,views=analyze();print(len(tasks),len(ref),len(views),'OK')
