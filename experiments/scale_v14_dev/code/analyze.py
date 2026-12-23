"""Join to the independently archived functional reference only after validating all predictions."""
import itertools,json
from pathlib import Path
import study_run as study
from study_io import load,save,sha

HERE=study.HERE
REF=study.EXP/'scale_v13_dev/code_reference'
def main():
    for phase in ('method','design','generation','evaluation_inputs','predictions'):study.lib.verify(phase)
    assert sha(REF/'reference.before-doc-fix.lock.json')=='9de563828a47adb48823e34db38104e6daac5e4a3a087eec0cd8d99bd9583af2'
    assert sha(REF/'reference.lock.json')=='32fc2003a49c4b19833592b509fa945a8e064a961cfdd8090d28ee04adf9e107'
    old_pins=load(REF/'reference.before-doc-fix.lock.json')['sha256']
    pins=load(REF/'reference.lock.json')['sha256']
    assert all(pins[k]==v for k,v in old_pins.items() if k!='README.md')
    assert sha(REF/'reference.json')=='8466923881ba5249686577c82d8def831ed25e2a48b1855fcc0930fcaf9f7bb2'
    assert sha(REF/'reference.json')==pins['reference.json']
    truth={(x['task'],x['query']):x for x in load(REF/'reference.json')['rows'] if x['both_queries_have_novel_final_patch']}
    rows=load(HERE/'predictions.json')['rows']; tickets=load(HERE/'score_index.json');gen=load(HERE/'rubrics.json')
    assert len(rows)==len(tickets)==32 and set(truth)==set((t,q) for t in study.P['tasks'] for q in ('Q1','Q2'))
    joined=[]
    for r in rows:
        a=truth[r['task'],r['query']]
        assert r['gen_id']==gen[r['task']][r['arm']]['gen_id']
        assert a['native_sha256']==load(HERE/'materials'/r['task']/(r['query']+'.json'))['source_sha256']
        assert sha(REF/a['archive'])==a['report_sha256']
        correct='satisfied' if a['resolved'] else 'violated'
        joined.append({**r,'expected_state':correct,'correct':r['state']==correct,'official_report_sha256':a['report_sha256']})
    def metrics(v):
        return {'n':len(v),'correct':sum(x['correct'] for x in v),'accept_unresolved':sum(x['state']=='satisfied' and x['expected_state']=='violated' for x in v),'reject_resolved':sum(x['state']=='violated' and x['expected_state']=='satisfied' for x in v),'unknown':sum(x['state']=='unknown' for x in v),'not_applicable':sum(x['state']=='not_applicable' for x in v),'missing':sum(x['state'] is None for x in v)}
    sums={arm:metrics([r for r in joined if r['arm']==arm]) for arm in study.arms}
    by={arm:{t:metrics([r for r in joined if r['arm']==arm and r['task']==t]) for t in study.P['tasks']} for arm in study.arms}
    comparisons={}
    for a,b in (('evidence_generic','coverage_generic'),('evidence_conditional','evidence_generic'),('evidence_conditional','coverage_generic'),('coverage_generic','random_generic')):
        diffs={t:by[a][t]['correct']-by[b][t]['correct'] for t in study.P['tasks']}
        comparisons[a+' minus '+b]={'per_task_delta_correct_of_two':diffs,'win_tie_loss_tasks':[sum(x>0 for x in diffs.values()),sum(x==0 for x in diffs.values()),sum(x<0 for x in diffs.values())],'mean_query_accuracy_difference':sum(diffs.values())/8}
    usage=load(HERE/'costs.json')
    save(HERE/'comparison.json',{'population':'development. Four reused scientific-maintenance issues selected by strict patch-level identity prior to this run. Prior reference known to study organizers; blinded isolated model inputs.','official_reference_sha256':sha(REF/'reference.json'),'prediction_lock_sha256':sha(HERE/'predictions.lock.json'),'truth_counts':{'resolved':sum(v['resolved'] for v in truth.values()),'unresolved':sum(not v['resolved'] for v in truth.values())},'by_arm':sums,'by_task':by,'paired':comparisons,'costs':{p:{k:v for k,v in d.items() if k!='jobs'} for p,d in usage.items()},'rows':joined})
    print('joined',sums)
if __name__=='__main__':main()
