"""Development-based sensitivity for a future tool test; no confirmatory trajectory or label is read."""
from pathlib import Path
import sys
from statistics import mean,stdev
from collections import defaultdict
from analysis18 import D,EXP,load,save,sha
sys.path.insert(0,str(EXP/'scale_v2_dev/formal_planning'))
from formal_plan import sensitivity

def main():
    current=load(D/'analysis.json')['summary']['primary']['all']['contrasts']['grounded_ledger_vs_coverage']
    families={r['task_id']:r['family_id'] for r in load(D/'split.lock.json')['selection']}
    data={}
    for unit in ('task','family'):
        n=len(families) if unit=='task' else len(set(families.values()))
        m={}
        for term in ('miss_reduction','extra_false_penalty'):
            rows=current[term]['task_differences'];groups=defaultdict(list)
            for t,v in rows.items():groups[families[t] if unit=='family' else t].append(v)
            units=[mean(v) for v in groups.values()]
            m[term]={'n':len(units),'coverage':len(units)/n,'mean':mean(units) if units else None,
                  'sd':stdev(units) if len(units)>1 else None}
        pos=m['miss_reduction'];neg=m['extra_false_penalty'];scenarios=[]
        if pos['n']>0 and neg['n']>0:
            for sd1,sd2,kind in [(pos['sd'],neg['sd'],'observed'),(.05,.03,'illustrative low variance'),(.10,.05,'illustrative moderate variance'),(.20,.10,'illustrative high variance')]:
                if not sd1 or not sd2:
                    scenarios.append({'kind':kind,'status':'finite pilot has insufficient measured variance; zero empirical SD is not a zero population SD'})
                    continue
                for gap,harm,design in [(.08,0.,'hypothetical 8-point gain with zero harm'),(pos['mean'],neg['mean'],'plug-in recorded development effects')]:
                    scenarios.append(dict(sensitivity(sd1,sd2,gap,harm,pos['coverage'],neg['coverage'],unit),kind=kind,assumption=design))
        data[unit]={'units':n,'positive':pos,'negative':neg,'scenarios':scenarios}
    save(D/'formal_sensitivity.json',{'analysis_sha256':sha(D/'analysis.json'),'inputs':'18 distinct task IDs in 9 previously seen families, actual paired C/R outcomes. No assumption that the formal families have the same distribution.',
        'estimand':'5pp point target and positive two-sided 95% interval on missed violations; optional one-sided 95% noninferiority against +2pp false penalties. Illustrative normal-power calculation with .90 for each gate, .80 joint by union bound under assumed scenario. Family analysis weights each eligible family equally.',
        'interpretation':'A planned value of roughly 90 across domains remains provisional. Small correlated development data and zero empirical discrepancies do not certify effect, population variance or sample size. Candidate method must be frozen and independent usable labels verified before a confirmatory test.',
        'results':data})
if __name__=='__main__':main()
