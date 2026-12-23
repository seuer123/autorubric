"""Offline paired C/R planning from published v11 rows. No source trajectory or reserve label access."""
from collections import Counter,defaultdict
from pathlib import Path
from random import Random
from statistics import mean,stdev,NormalDist
import hashlib,json,math
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
A=EXP/'scale_v11_dev/replay_audit'
FILES={'joined':A/'joined_cells.json','audit':A/'independent_statistics.json','cluster_check':A/'family_reconstruction.json',
       'old_planning':EXP/'scale_v2_dev/formal_planning/formal_plan.py','agentchange_metadata_summary':EXP/'scale_v15_dev/goalshift/sample_floor.json',
       'oro_role_manifest':EXP/'scale_v15_dev/oro/role_roster.json','oro_metadata_inventory':EXP/'scale_v15_dev/oro/inventory.json'}
B=4000
SEED='published-v11-family-planning-v1'
SCENARIOS=[(.05,0),(.07,0),(.08,0),(.08,.01),(.10,0),(.08,.02)]
Z=NormalDist().inv_cdf
def load(k):return json.loads(FILES[k].read_bytes())
def pctile(v,p):
    v=sorted(v);a=(len(v)-1)*p;i=int(a)
    return v[i]+(a-i)*(v[min(i+1,len(v)-1)]-v[i])
def build():
    data=load('joined')['rows'];task=defaultdict(lambda:[[],[]]);fam={};cells=Counter();gains=Counter();baseline=[[],[]]
    bytask_bad=defaultdict(lambda:[[],[]])
    for r in data:
        t=r['task'];fam[t]=r['family'];tmp=task[t];ref=r['ref']
        if ref=='violated':axis=0
        elif ref in ('satisfied','not_applicable'):axis=1
        else:continue
        a,b=[r['arms'][arm]['aligned']=='violated' for arm in ('coverage','route_evidence')]
        delta=int(b)-int(a)
        tmp[axis].append(delta)
        bytask_bad[t][axis].append(1-int(a) if axis==0 else int(a))
        cells[(axis,delta)]+=1
    points={t:tuple(mean(v) if v else None for v in vs) for t,vs in task.items()}
    sums=load('audit')['stages']['aligned']['consensus']['contrasts']['route_evidence_vs_coverage']
    metrics=['miss_reduction','extra_false_penalty'];groups=defaultdict(list)
    for t,v in points.items():groups[fam[t]].append(v)
    actual=[];headroom=[]
    for i,k in enumerate(metrics):
        vals={t:v[i] for t,v in points.items() if v[i] is not None}
        assert vals==sums[k]['differences']
        headroom.append(mean(mean(b[i]) for b in bytask_bad.values() if b[i]))
        actual.append({'eligible_tasks':len(vals),'eligible_families':len({fam[t] for t in vals}),'mean':mean(vals.values()),
           'sample_sd':stdev(vals.values()),'task_signed_counts':dict(Counter('zero' if v==0 else 'positive' if v>0 else 'negative' for v in vals.values())),
           'cell_signed_counts':{str(d):cells[i,d] for d in [-1,0,1]},'published_ci':load('cluster_check')['metrics'][k]})
    return points,groups,fam,{'tasks':len(points),'families':len(groups),'jointly_eligible_tasks':sum(all(z is not None for z in v) for v in points.values()),
                          'baseline_miss_rate':headroom[0],'baseline_false_rate':headroom[1],'metrics':dict(zip(metrics,actual))}
def bootstrap(n,f,points,groups):
    rng=Random(SEED+str((n,f)));sample=list(points.values());g=list(groups.values());draw=[]
    degenerate=[]
    for _ in range(B):
        # Sample families, then complete paired tasks within each. Equal planned family budgets.
        # f=None is the optimistic independent-task model. Entire joint vectors are drawn.
        arr=rng.choices(sample,k=n) if f is None else [item for i,fam in enumerate(rng.choices(g,k=f)) for item in rng.choices(fam,k=n//f+int(i<n%f))]
        xs=[[v[i] for v in arr if v[i] is not None] for i in (0,1)]
        if all(xs):
            draw.append(tuple(sum(y)/len(y) for y in xs))
            degenerate.append(all(y==0 for y in xs[1]))
    centers=[mean(v[i] for v in draw) for i in (0,1)]
    residual=[tuple(v[i]-centers[i] for i in (0,1)) for v in draw]
    # Pivotal interval: lower benefit = estimate - q.975(error), upper harm = estimate - q.05(error).
    tails=[pctile([v[i] for v in residual],p) for i,p in [(0,.975),(1,.05)]]
    out=[]
    for b,h in SCENARIOS:
        eligible=[b+x>=.05 and b+x>tails[0] and h+y<=.02 and h+y-tails[1]<=.02 for x,y in residual]
        conservative=[b+x>=.05 and b+x>tails[0]+1e-12 and h+y<=.02 and h+y-.02<tails[1]-1e-12 for x,y in residual]
        out.append({'assumed_benefit':b,'assumed_harm':h,'joint_pass_linearized':sum(eligible)/B,
                    'joint_pass_ties_conservative':sum(conservative)/B,
                    'joint_pass_also_requiring_observed_harm_discordance':sum(ok and not zero for ok,zero in zip(conservative,degenerate))/B})
    return {'n':n,'assumed_independent_families':f,'replicates':B,'complete':len(draw),'sim_center':centers,
            'historical_resamples_no_harm_discordance':sum(degenerate)/len(draw),'error_sd':[stdev([v[i] for v in residual]) for i in (0,1)],'pivotal_critical_errors':tails,
            'joint_gate_estimates':out,'mc_se_up_to':.5/math.sqrt(B)}
def requirements(sim):
    # Same family size/dependence shape, acquire additional independent blocks, so SE scales with 1/sqrt(n).
    n=sim['n'];f=sim['assumed_independent_families'];sb,sh=sim['error_sd'];out=[]
    for b,h in SCENARIOS:
        if b<=.05 or h>=.02:
            out.append({'benefit':b,'harm':h,'status':'at decision boundary; no high-power finite design promised'});continue
        need=math.ceil(n*max(((Z(.975)+Z(.9))*sb/b)**2,(Z(.9)*sb/(b-.05))**2,((Z(.95)+Z(.9))*sh/(.02-h))**2))
        out.append({'benefit':b,'harm':h,'approx_tasks':need,'approx_new_independent_family_design_total':None if f is None else math.ceil(f*need/n)})
    return out
def main():
    points,groups,fam,old=build()
    meta=load('agentchange_metadata_summary');oro=load('oro_role_manifest');orol=load('oro_metadata_inventory')
    assert meta['reserve_tasks']==47 and meta['reserve_goal_sequence_proxy_groups']==15 and len(oro['reserve_ids'])==45
    sims={v:bootstrap(n,f,points,groups) for v,n,f in [('agentchange_iid_upper_assumption',47,None),('agentchange_proxy_independence_assumed',47,15),('oro_hypothetical_iid',45,None),('oro_hypothetical_15_independent_families',45,15)]}
    out={'observed':old,'historical_task_vectors':[{"task":t,"family":fam[t],"miss_benefit":v[0],"false_harm":v[1]} for t,v in sorted(points.items())],'inputs':{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in FILES.items()},
         'role_only':{'AgentChangeBench':{'reserve':47,'proxy_groups':15,'proxies_without_development_tasks':9},'ORO':{'reserve':45,'public_family_categories_all_90':orol['families'],'independent_families_verified':None}},
         'scenarios':sims,'approx_sizing':{k:requirements(v) for k,v in sims.items()},
         'zero_extra_false_exact_unit_floor':meta['exact_n_floor_in_zero_events_case'],'zero_extra_upper':{str(n):1-.05**(1/n) for n in [15,45,47,90,149]},
         'opportunity_definition':'q is the fraction of positive-eligible task weight exposed to a distinct actionable contrast, and only those units may benefit; this is a structural upper bound when there are no off-opportunity effects. The development finding 1/6 is a stress setting, not an estimate of eligible prevalence.', 'opportunity_sensitivity':{str(q):{'required_avg_gain_among_opportunities_for_5pp':.05/q} for q in [1,1/2,1/6,1/12,1/24]},
         'scope':'All simulations transport archived v11 joint residuals and missing eligibility to hypothetical effects and family counts. No reserve outcomes; no evidence for independent proxy families. Finite empirical harm support creates ties and leaves some samples with zero historical directional discordance. Linearized and deliberately more conservative tie/floor stress rates are diagnostics, not calibrated power of the preregistered bootstrap. Joint success requires task-weighted gain >=5pp, lower two-sided 95% bound >0, and upper one-sided 95% extra false <=2pp. Critical values estimated once from centered archived resampling rather than per-replicate nested intervals. Conditional power approximation only; highly sparse false penalties. Sample sizes target >=90% marginal power for each endpoint / >=80% joint by union bound; benefit point and CI share the same statistic. Holding family counts fixed is not the sample-size scaling scenario. No across-source pooling.'}
    path=HERE/'power.json';s=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
    path.write_text(s)
    print(old['metrics']['miss_reduction']['mean'],old['metrics']['extra_false_penalty']['mean'])
    for k,v in sims.items():print(k,[(x['assumed_benefit'],x['assumed_harm'],round(x['joint_pass_ties_conservative'],3)) for x in v['joint_gate_estimates']],out['approx_sizing'][k][2])
if __name__=='__main__':main()
