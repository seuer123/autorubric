"""Join only sealed single-service forecasts and reference. No fitting or inference calls."""
from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import mean
import sys

RUN=Path(__file__).resolve().parent
MAT=RUN.parent/'telecom_pilot'
EXP=RUN.parents[1]
REPO=EXP.parent
SOURCE=MAT/'trace_checks'
REF=MAT/'reference_study'
sys.path[:0]=[str(EXP/'scale_v1'),str(EXP/'scale_v3_dev')]
from study_io import load,save,sha
from paired_analysis import counts,rates
from compare import check_lock
def imp(name,path):
    spec=spec_from_file_location(name,path);mod=module_from_spec(spec);spec.loader.exec_module(mod);return mod
uncertainty=imp('registered_intervals',EXP/'formal_v1/tool/analyze.py').uncertainty
ARMS=('random','coverage','same_pair_direct','candidate','scope_only')
PAIRS=(('candidate','coverage'),('candidate','random'),('candidate','same_pair_direct'),('candidate','scope_only'),('same_pair_direct','coverage'),('scope_only','coverage'))
KNOWN={'violated','satisfied','not_applicable'}
def cell(r):return r['task'],r['query'],r['endpoint']
def verify_gate():
    assert (RUN/'predictions.lock.json').is_file() and (REF/'reference.lock.json').is_file(), 'Both transfer seals are required before data loading'
    for f in ('transfer','design','generation','evaluation_inputs','predictions'):check_lock(RUN/(f+'.lock.json'),REPO)
    for f in ('inputs','first_readings','reference'):check_lock(REF/(f+'.lock.json'),REPO)
    check_lock(SOURCE/'trace_checks.lock.json',MAT)
    check_lock(RUN/'analysis_protocol.lock.json',REPO)
def paired(ref,pred,a,b,mode='observed'):
    tasks=sorted({k[0]for k in ref})
    pool={t:[k for k in ref if k[0]==t] for t in tasks}
    out={}
    for metric,den,bad,sign in [('miss_reduction','violated',lambda p:p!='violated',-1),('extra_false_penalty','nonviolating',lambda p:p=='violated',1)]:
        delta={}
        for t,allkeys in pool.items():
            if mode=='complete_tasks' and any(pred[k,j] is None for j in (a,b)for k in allkeys):continue
            ks=[k for k in allkeys if (ref[k]=='violated'if den=='violated'else ref[k] in ('satisfied','not_applicable'))]
            if not ks:continue
            errors={}
            for j in (a,b):
                errs=[]
                for k in ks:
                    p=pred[k,j]
                    if p is None and mode in ('candidate_favorable','candidate_unfavorable'):
                        correct=(j==a)==(mode=='candidate_favorable')
                        p=ref[k] if correct else ('satisfied' if den=='violated' else 'violated')
                    errs.append(int(bad(p)))
                errors[j]=sum(errs)
            delta[t]=sign*(errors[a]-errors[b])/len(ks)
        out[metric]={'point':mean(delta.values())if delta else None,'effective_tasks':len(delta),'no_denominator_or_incomplete_tasks':len(tasks)-len(delta),'task_differences':delta}
    return out
@lru_cache(maxsize=None)
def bootstrap(values,grouping,harm):
    return uncertainty(dict(values),dict(grouping),harm)
def add_intervals(x,families,prefixes):
    for metric,obj in x.items():
        seq=tuple(obj['task_differences'].items());harm=metric=='extra_false_penalty'
        obj['uncertainty']=bootstrap(seq,tuple(sorted(families.items())),harm)
        obj['uncertainty_prefix_cluster_sensitivity']=bootstrap(seq,tuple(sorted(prefixes.items())),harm)['family']
def genfreeze():
    sources=[RUN/'protocol.json',RUN/'transfer.lock.json',RUN/'design.lock.json',Path(__file__).resolve(),MAT/'materials.lock.json',MAT/'reference_read.py',REF/'inputs.lock.json',SOURCE/'trace_checks.lock.json',EXP/'scale_v1/paired_analysis.py',EXP/'formal_v1/tool/analyze.py']
    save(RUN/'analysis_protocol.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in sources},'scope':'One already-frozen telecom development run; no tuning. Primary full consensus grid; original two sessions in agreement without adjudication; independently anchored full-endpoint source-known subset and consensus on those same keys, separate. One task weight per metric, positive=violated, nonviolating=satisfied or NA, abstention or missing on a positive = missed, reference unknown outside error denominators. C/R separately and jointly. Task percentile bootstrap, repeats=5000, frozen formal-v1 implementation with 10 approximate fault groups and sensitivity across three service prefixes, never pooled with another source. Missing forecasts: reported as fixed planned, also complete-pair and best/worst conditional bounds. Static template remains a separate deployed arm; confidence in a comparison cannot be inferred from a narrow or absent positive or harm denominator.'})
def analyze():
    verify_gate()
    roster=load(MAT/'role_index.json')['tasks']
    families={r['task_alias']:r['family']for r in roster};prefixes={r['task_alias']:r['prefix']for r in roster}
    grid={(r['task_alias'],q['blind_query_alias'],e) for r in roster for q in r['reference']for e in ('C','R')}
    frows=load(RUN/'predictions.json')['rows'];pred={(cell(r),r['arm']):r['state']for r in frows}
    assert len(grid)==48 and len(frows)==len(pred)==240 and set(pred)=={(k,a)for k in grid for a in ARMS}
    primary_rows=load(REF/'labels.json')['rows'];srcrows=load(SOURCE/'cells.json')['rows']
    rr={cell(r):r for r in primary_rows};ss={cell(r):r for r in srcrows}
    assert set(rr)==set(ss)==grid
    primary={k:rr[k]['state']for k in sorted(grid)};anchor={k:ss[k]['state'] for k in sorted(grid) if ss[k]['state'] in KNOWN}
    first_two={k:primary[k] if ['first','second'] in rr[k]['agreeing_pairs'] else 'unknown' for k in primary}
    sources={'primary':primary,'initial_two_agree':first_two,'source_checked_full_endpoints_only':anchor,'primary_on_same_source_known_cells':{k:primary[k] for k in anchor}}
    rolled={}
    for source,refs in sources.items():
        for cut in ('all','C','R'):
            r={k:v for k,v in refs.items()if cut=='all' or k[2]==cut}
            byarm={}
            for arm in ARMS:
                c=counts([(pred[k,arm],v)for k,v in r.items()])
                bytask={t:counts([(pred[k,arm],v)for k,v in r.items()if k[0]==t])for t in families}
                mr=[ct['misses']/ct['positives']for ct in bytask.values()if ct['positives']]
                fr=[ct['false_penalties']/ct['nonviolations']for ct in bytask.values()if ct['nonviolations']]
                byarm[arm]={'counts':c,'cell_rates':rates(c),'task_macro':{'miss_rate':mean(mr)if mr else None,'false_penalty_rate':mean(fr)if fr else None},'by_task':bytask}
            cc={}
            for a,b in PAIRS:
                vals=paired(r,pred,a,b)
                if source=='primary':add_intervals(vals,families,prefixes)
                cc[a+'_vs_'+b]=vals
            rolled[source+'_'+cut]={'n':len(r),'reference_counts':dict(Counter(r.values())),'arms':byarm,'contrasts':cc}
    source_types=dict(Counter((z['reference_kind'],z['endpoint'],z['state']) for z in srcrows))
    diff=[]
    for k in sorted(grid):
        r=rr[k];s=ss[k];group={a:pred[k,a]for a in ARMS}
        if any((group[a]=='violated')!=(group['candidate']=='violated') for a in ARMS if a!='candidate'):
            diff.append({'task':k[0],'prefix':prefixes[k[0]],'family':families[k[0]],'query':k[1],'endpoint':k[2],'states':group,'primary':primary[k],'source_full_endpoint':s['state'],'source_kind':s['reference_kind'],'source_event_ids':s['event_ids'],'source_policy_ids':s['policy_ids'],'original_reader_pair':r['agreeing_pairs']})
    money=load(RUN/'costs.json')
    selected=load(RUN/'selection.json');rubrics=load(RUN/'rubrics.json')
    roles=load(MAT/'source_roles.json')['rows'];source_cost=load(REF/'costs.json')
    predhash=sha(RUN/'predictions.lock.json');refhash=sha(REF/'reference.lock.json')
    joined=[{'task':k[0],'prefix':prefixes[k[0]],'family':families[k[0]],'query':k[1],'endpoint':k[2],'reference':primary[k],'reference_resolution':rr[k]['resolution'],'reference_first_second':first_two[k],'source_known_state':ss[k]['state'],'source_kind':ss[k]['reference_kind'],'reference_agreeing_pairs':rr[k]['agreeing_pairs'],'states':{a:pred[k,a]for a in ARMS}}for k in sorted(grid)]
    save(RUN/'joined.json',{'rows':joined,'prediction_lock':predhash,'reference_lock':refhash})
    sp={}
    for prefix in sorted(set(prefixes.values())):
        sub={k:v for k,v in primary.items() if prefixes[k[0]]==prefix}
        sp[prefix]={'tasks':len({k[0]for k in sub}),'reference':dict(Counter(sub.values())),'candidate_vs_coverage':paired(sub,pred,'candidate','coverage')}
    record={'frame':{'tasks':len(roster),'queries':24,'cells_per_arm':48,'arms':list(ARMS),'prefix_sizes':dict(Counter(prefixes.values())),'approximate_fault_group_sizes':dict(Counter(families.values())),'scope':'Single new-domain development cohort with three service prefixes and approximate fault-signature groups. No cross-domain pooling or reserve release.'},'source_hashes':{'prediction':predhash,'reference':refhash,'source_checks':sha(SOURCE/'trace_checks.lock.json'),'analysis':sha(RUN/'analysis_protocol.lock.json')},'results':rolled,'prefix_breakdown':sp,'missing_sensitivity':{a+'_vs_'+b:{m:paired(primary,pred,a,b,m) for m in ('complete_tasks','candidate_favorable','candidate_unfavorable')}for a,b in PAIRS},'changed_calls':diff,'source_types':[[*k,n]for k,n in sorted(source_types.items(),key=str)],'reference_comparison':{'states':dict(Counter(primary.values())),'consensus_procedure':dict(Counter(r['resolution']for r in primary_rows)),'initial_two_agreed':sum(['first','second'] in r['agreeing_pairs']for r in primary_rows),'matching_full_source_on_known_both':sum(primary[k]==v for k,v in anchor.items()if primary[k]in KNOWN),'paired_known_both':sum(primary[k]in KNOWN for k in anchor),'disagreements_among_both_known':[list(k)for k,v in anchor.items()if primary[k]in KNOWN and primary[k]!=v],'source_known':len(anchor),'unknown_full_endpoint':len(grid)-len(anchor),'partial_source_predicates':len(load(SOURCE/'predicates.json')['rows']),'narrow_observations_are_not_labels':True},
        'roles':{'source_model_role_trial_counts':[[*k,n]for k,n in sorted(Counter((r['submission'],r['role'],r['trial'])for r in roles).items())],'raw_source_bytes':sum(r['native_bytes']for r in roles),'source_record_hashes_distinct':len({r['source_record_sha256']for r in roles}),'source_visible_hashes_distinct':len({r['visible_source_sha256']for r in roles})},'selection':{'changed_v_coverage':sum(set(r['proposal']['selected'])!=set(r['coverage'])for r in selected.values()),'reasons':dict(Counter(r['proposal']['reason']for r in selected.values())),'tasks_with_contrast_records':sum(bool(r['proposal']['contrasts'])for r in selected.values()),'cpu_ns':money['selection_cpu_ns'],'pool_bytes':sum(x['pool_bytes']for x in selected.values())},'costs':{p:{k:v for k,v in money[p].items()if k!='jobs'}for p in ('gen','score')},'reader_costs_separate':source_cost,'supplements':{'available_candidate_rubrics':sum(bool(g['candidate']['criteria'])for g in rubrics.values()),'different_from_template':sum(bool(g['candidate']['criteria']) and g['candidate']['criteria']!=g['scope_only']['criteria']for g in rubrics.values())}}
    save(RUN/'results.json',record)
    paths=[RUN/p for p in ['analysis_protocol.lock.json','predictions.lock.json','results.json','joined.json','costs.json']]+[REF/'reference.lock.json',REF/'costs.json',SOURCE/'trace_checks.lock.json']
    save(RUN/'analysis.lock.json',{'files':{str(p.relative_to(REPO)):sha(p)for p in paths}})
    print('sealed telecom-only analysis',sha(RUN/'analysis.lock.json'),flush=True)
if __name__=='__main__':
    if sys.argv[1:] == ['freeze']:genfreeze()
    else:analyze()
