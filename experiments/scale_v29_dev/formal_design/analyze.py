"""Reproduce predeclared task-paired planning using Python's standard library."""
from collections import Counter, defaultdict
from math import ceil, exp, expm1, fsum, lgamma, log, log1p, sqrt
from random import Random
from statistics import NormalDist, mean, stdev
import json

from prelock import EXP, HERE, FILES, save, sha

Z = NormalDist().inv_cdf

def load(k):
    return json.loads((EXP / FILES[k]).read_bytes())

def quantile(data, p):
    v = sorted(data)
    x = p*(len(v)-1)
    i = int(x)
    return v[i] + (x-i)*(v[min(i+1,len(v)-1)]-v[i])

def binom_cdf(k,n,p):
    if k < 0: return 0.0
    if k >= n or p == 0: return 1.0
    if p == 1: return 0.0
    return min(1.0, fsum(exp(lgamma(n+1)-lgamma(j+1)-lgamma(n-j+1)+j*log(p)+(n-j)*log1p(-p)) for j in range(k+1)))

def upper_cp(k,n):
    if k == 0: return -expm1(log(.05)/n)
    if k == n: return 1.0
    lo,hi = 0.0,1.0
    for _ in range(65):
        mid = (lo+hi)/2
        if binom_cdf(k,n,mid) > .05: lo=mid
        else: hi=mid
    return hi

def exact():
    floors = {k:next(n for n in range(k+1,1000) if upper_cp(k,n)<=.02) for k in (0,1)}
    goal=floors[0]
    by_p={}
    for p in (.25,.5,.75,1.):
        def prob(n): return 1-binom_cdf(goal-1,n,p)
        lo,hi=goal-1,goal*6
        while hi-lo>1:
            n=(lo+hi)//2
            if prob(n)>=.90: hi=n
            else: lo=n
        by_p[str(p)]={"smallest_recruited_for_90pct_attainment":hi,"attainment":prob(hi),"previous":prob(hi-1)}
    return {"scope":"Any newly penalized task, independent and truly evaluable. Separate conservative risk from paired net loss.", "floors":floors,"upper95":{n:{k:upper_cp(k,n) for k in (0,1)} for n in (12,20,24,27,38,47,50,57,71,90,149,200)},"binomial_90pct_chance_to_obtain_149":by_p}

def analytic_sizing(d,h,qp,qn,pp,pn,cluster,icc):
    if abs(d)>qp or abs(h)>qn:
        raise ValueError("Inconsistent signed discordance model")
    se_b=min((d-.05)/Z(.9),d/(Z(.975)+Z(.9)))
    se_h=(.02-h)/(Z(.95)+Z(.9))
    eff_pos=(qp-d*d)/se_b**2
    eff_neg=(qn-h*h)/se_h**2
    deff=1+(cluster-1)*icc
    families=ceil(max(eff_pos/pp,eff_neg/pn)*deff/cluster)
    return {"required_tasks_approx":cluster*families,"families_approx":families,"effective_pos_ceil":ceil(eff_pos),"effective_neg_ceil":ceil(eff_neg),"limiting_axis":"benefit" if eff_pos/pp>=eff_neg/pn else "harm"}

def grid():
    out=[]
    for d in (.07,.08,.10):
        for h in (0,.01):
            for qp in (.10,.20,.35):
                for qn in (.02,.05,.10):
                    for pp in (.25,.50,.75):
                        for cluster,icc in [(1,0),(3,.25),(3,.5)]:
                            out.append(dict(benefit=d,harm=h,positive_discordance=qp,negative_discordance=qn,p_positive_task=pp,p_nonviolation_task=.75,tasks_per_family=cluster,icc=icc,**analytic_sizing(d,h,qp,qn,pp,.75,cluster,icc)))
    return out

def strata():
    d=load("bfcl")
    out={}
    for name,rows in [
        ("all",d["rows"]),("active",[r for r in d["rows"] if r["activated"]]),("inactive",[r for r in d["rows"] if not r["activated"]]),
        *[(k,[r for r in d["rows"] if r["task"] in d["cohorts"][k]]) for k in ("v27_replay","other_development")]
    ]:
        t=defaultdict(dict)
        for r in rows:
            if r['arm'] in ('coverage','scoped'):
                t[(r['task'],r['common_query_digest'],r['endpoint'])][r['arm']]=(r['reference'],r['state'])
        task=defaultdict(lambda:defaultdict(list));cells=Counter(); changed=Counter()
        for (name_id,q,ep),rec in t.items():
            ref,a=rec['coverage'];ref2,b=rec['scoped'];assert ref==ref2
            cells[ref]+=1; task[name_id]['all'].append(ref)
            if ref not in ('satisfied','violated'): continue
            x=int(b=='violated')-int(a=='violated')
            task[name_id][ref].append(x)
            changed[(ref,x)]+=1
        out[name]={"tasks":len(task),"cells":len(t),"reference":dict(cells),"active_for_both_metrics":sum(bool(g['violated'] and g['satisfied']) for g in task.values()),"eligible_tasks":{state:sum(bool(g[state]) for g in task.values()) for state in ('violated','satisfied')},"task_weighted":{state:mean(mean(g[state]) for g in task.values() if g[state]) for state in ('violated','satisfied')},"paired_cell_signed_counts":{state:{sign:changed[(state,sign)] for sign in [-1,0,1]} for state in ('violated','satisfied')}}
    return out

def calibrate():
    old=load("historical")
    arms=load("formal")['analyses']['consensus']['arms']
    candidate,base=[arms[k]['by_task'] for k in ('route_evidence','coverage')]
    fam=defaultdict(list);eligible=Counter();examples={};baseline={}
    for row in old['historical_task_vectors']:
        t=row['task'];c=candidate[t];b=base[t]
        assert all(c[k]==b[k] for k in ('cells','positives','nonviolations'))
        al=[c['positives'],c['nonviolations']]
        vals=[(b['misses']-c['misses'])/al[0] if al[0] else None,(c['false_penalties']-b['false_penalties'])/al[1] if al[1] else None]
        fam[row['family']].append(vals)
        examples[t]=vals
        baseline[t]=[(b['misses']/al[0]) if al[0] else None,(b['false_penalties']/al[1]) if al[1] else None]
        eligible['both']+=int(all(v is not None for v in vals))
    assert set(examples)==set(base)==set(candidate)
    groups=[]
    for arr in fam.values():
        v=[[t[j] for t in arr if t[j] is not None] for j in range(2)]
        groups.append((len(arr),len(v[0]),sum(v[0]),len(v[1]),sum(v[1])))
    allvals=[[t[j] for t in examples.values() if t[j] is not None] for j in range(2)]
    means=list(map(mean,allvals))
    empirical={"tasks":len(base),"families":len(fam),"family_size_histogram":dict(Counter(x[0] for x in groups)),"eligible":list(map(len,allvals)),"both":eligible["both"],"eligible_families":[sum(bool(g[j]) for g in groups) for j in (1,3)],"observed_points":means,"sd_task":list(map(stdev,allvals)),"coverage_task_error_rates":[mean(t[j] for t in baseline.values() if t[j] is not None) for j in range(2)],"aligned_v11":old["observed"]}
    out={}
    for n in (12,23,50,75,150):
        rng=Random(f"v29-family-calibration-v1|{n}");errors=[];sizes=[]
        for _ in range(4000):
            sampled=rng.choices(groups,k=n);tot,num,s,num2,s2=map(sum,zip(*sampled))
            if not num or not num2:continue
            errors.append((s/num-means[0],s2/num2-means[1]))
            sizes.append(tot)
        miss,harm=zip(*errors);hi=quantile(miss,.975);lo=quantile(harm,.05)
        benefit,margin=.08,0.0
        passes=sum(benefit+x>=.05 and benefit+x-hi>0 and margin+y<=.02 and margin+y-lo<=.02 for x,y in errors)
        v=passes/len(errors)
        out[n]={"fixed_seed_bootstrap_draws":4000,"valid":len(errors),"mean_tasks":mean(sizes),"median_tasks":quantile(sizes,.5),"task_count_q025_q975":[quantile(sizes,.025),quantile(sizes,.975)],"one_sided_error_cutoffs":[hi,lo],"joint_success_scenario":v,"mc_se":sqrt(v*(1-v)/len(errors))}
    return empirical,out

def main():
    lock=json.loads((HERE/'design.lock.json').read_bytes())
    for f,h in lock['files'].items():assert sha(HERE/f)==h
    for f,h in lock['published_inputs'].items():assert sha(EXP/f)==h
    source=load('supply')
    supply={k:{key:v for key,v in x.items() if key in ('remaining_count','independent_families_certified','available_proxy_count','remaining_proxies_unseen_in_used','two_support_models_and_disjoint_third_query_model','strict_prefixes_absent_from_registered','strict_title_prefix_histogram','recorded_family_histogram')} for k,x in source['capacity'].items()}
    app=load('appworld')['groups']['remaining_127_whole_generators']; other=load('inventory')
    src_summary={k:v['overall'] for k,v in source['reference_audit'].items()}
    obs,boot=calibrate();s=strata();e=exact()
    assert s['all']['tasks']==27 and s['all']['eligible_tasks']=={'satisfied':23,'violated':13}
    assert e['floors']=={0:149,1:236}
    code_candidates=other['code']['remaining_issue_ids']
    out={"design_sha256":sha(HERE/'design.lock.json'),"v28_paired":s,"prior_source_reference_denominators":src_summary,"supply":supply,"other_structural_limits":{"appworld_eligible_type": "single app; ordinary shopping unconfirmed for intact families","unexplored_appworld_generator_ceiling":app['generators_with_any_single_app'],"single_app_variants_in_whole_generators":app['single_app_task_ids'],"v28_new_formal_appworld":load('latest_appworld')['new_formal_tasks'],"code_unallocated_screenable":code_candidates,"web_ordinary_site_candidate_ceiling":other['web']['same_four_site_filter'],"v28_code_tasks":len(set(r['task'] for r in load('v28_code')['rows'])),"v28_code_paired_distinct_queries":len(set(r['query'] for r in load('v28_code')['rows']))},"original_formal_calibration":obs,"original_formal_family_resample":boot,"analytic_sensitivity":grid(),"exact_extra_harm":e}
    save("results.json",out)
    return out

if __name__=="__main__":
    result=main()
    print("Archived tasks and families:",result["original_formal_calibration"]["tasks"],result["original_formal_calibration"]["families"])
    print("Analytic scenarios:",len(result["analytic_sensitivity"]))
