"""Read references only after frozen forecasts. One planned task weight."""
import importlib.util,sys
from pathlib import Path
from statistics import mean
from collections import Counter,defaultdict
D=Path(__file__).resolve().parent;EXP=D.parents[1];BASE=EXP/'scale_v3_dev/next_cohort';REPO=EXP.parent
sys.path.insert(0,str(EXP/'scale_v3_dev'))
import compare
from paired_analysis import counts,rates
from study_io import load,save,sha
def impl(path):
 spec=importlib.util.spec_from_file_location('fixed_interval',path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
interval=impl(EXP/'formal_v1/tool/analyze.py').uncertainty
ARMS=['random','coverage','same_pair','candidate','scope_only']
PAIRS=[('candidate','coverage'),('candidate','random'),('candidate','same_pair'),('same_pair','coverage'),('candidate','scope_only')]
def delta(ref,pred,a,b,which,sub=False):
 res={};tasks=sorted({k[0] for k in ref})
 for var,metric,sign in [('miss_reduction','miss_rate',-1),('extra_false_penalty','false_penalty_rate',1)]:
  ds={}
  for t in tasks:
   ks=[k for k in ref if k[0]==t]
   if sub and any(pred[k,j]['state'] is None for k in ks for j in [a,b]):continue
   ps=[]
   for j in (a,b):
    cells=[]
    for k in ks:
     v=pred[k,j]['state'];r=ref[k]
     if v is None and which in ('best','worst') and r in ('satisfied','not_applicable','violated'):
      correct=(j==a)==(which=='best');v=r if correct else ('satisfied' if r=='violated' else 'violated')
     cells.append((v,r))
    ps.append(rates(counts(cells))[metric])
   if all(x is not None for x in ps):ds[t]=sign*(ps[0]-ps[1])
  res[var]={'point':mean(ds.values()) if ds else None,'effective_tasks':len(ds),'task_differences':ds}
 return res
def main():
 for k in ('method','design','generation','evaluation_inputs','predictions'):compare.check_lock(D/(k+'.lock.json'),REPO)
 compare.FRESH=BASE;ev,pol=compare.grid(BASE/'scoring');pred=compare.prediction(D,ev,ARMS)
 refs={v:compare.fresh_ref(v,ev,pol) for v in ('primary','repeat')}
 refs['agreed']={k:v if v==refs['repeat'][k] else 'unknown' for k,v in refs['primary'].items()}
 field=EXP/'scale_v6_dev/field_audit';compare.check_lock(field/'delivery.lock.json',field)
 lookup={(t['task'],q['query_id'],ep):q['endpoint'][ep] for t in load(field/'fields.json') for q in t['queries'] for ep in ('C','R')}
 assert len(ev)==len(lookup)==72 and set(ev)==set(lookup);refs['sealed_field_subset']={k:v for k,v in lookup.items() if v}
 fam={r['task_id']:r['family_id'] for r in load(BASE/'split.lock.json')['selection']};roll={}
 for source,rr in refs.items():
  for cut in ('all','C','R'):
   ref={k:v for k,v in rr.items() if cut=='all' or k[2]==cut};arms={}
   for a in ARMS:
    c=counts([(pred[k,a]['state'],r) for k,r in ref.items()]);arms[a]={'counts':c,'rates':rates(c)}
   contrasts={}
   for a,b in PAIRS:
    p=delta(ref,pred,a,b,'unchanged')
    if source=='primary':
     for name,entry in p.items():entry['uncertainty']=interval(entry['task_differences'],fam,name=='extra_false_penalty')
    contrasts[a+'_vs_'+b]=p
   roll[source+'_'+cut]={'n':len(ref),'arms':arms,'contrasts':contrasts}
 primary=refs['primary'];changes=[];bounds={}
 for a,b in PAIRS:
  pair=a+'_vs_'+b
  for k,r in primary.items():
   aa=pred[k,a]['state'];bb=pred[k,b]['state']
   if (aa=='violated')!=(bb=='violated'):changes.append({'pair':pair,'task':k[0],'query':k[1],'endpoint':k[2],'candidate_arm':a,'other_arm':b,'a_state':aa,'b_state':bb,'primary':r,'repeat':refs['repeat'][k],'source_field':lookup[k]})
  bounds[pair]={s:delta(primary,pred,a,b,s,s=='complete_paired') for s in ('complete_paired','best','worst')}
 sel=load(D/'selection.json');rules=load(D/'rubrics.json');cost=load(D/'costs.json')
 out={'frame':{'tasks':18,'queries':36,'cells_per_arm':72,'arms':5,'scope':'Previously developed old18. Descriptive only.'},'results':roll,'missing_sensitivity':bounds,'changed_binary_calls':changes,'selection':{'distinct_pair_vs_coverage':sum(set(r['selection']['selected'])!=set(r['coverage']) for r in sel.values()),'reason_counts':dict(Counter(r['selection']['reason'] for r in sel.values())),'pool_bytes':sum(r['pool_bytes'] for r in sel.values()),'cpu_ns':dict(sum((Counter(load(p)) for p in (D/'timing').glob('*.json')),Counter()))},'rule_lengths':{a:[len(x['rule'].split()) for groups in rules.values() for x in (groups[a]['criteria'] or [])] for a in ARMS},'source_coverage':dict(Counter(str(v) for v in lookup.values())),'actual_costs':{p:{k:v for k,v in v.items() if k!='jobs'} for p,v in cost.items()}}
 save(D/'results.json',out)
 print('joined',len(ev),'x',len(ARMS),flush=True)
if __name__=='__main__':main()
