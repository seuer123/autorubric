"""Join only the outcomes of the two structurally discordant tasks to their archived readings."""
from pathlib import Path
import sys
from compare import BASE,EXP,V1,load,save,sha,check_lock
from paired_analysis import counts
E=BASE/'branch_selector/effect'
def main():
    check_lock(E/'predictions.lock.json',EXP.parent)
    for name in ('design','generation','score_inputs'):
        check_lock(E/(name+'.lock.json'),EXP.parent)
    protocol=load(E/'protocol.json');tasks=set(protocol['observations']['expected_tasks'])
    raw=load(E/'predictions.json')['rows'];arms=('coverage','branch')
    pairs={(r['task_id'],r['source_query'],r['endpoint'],r['arm']):r for r in raw}
    grid={(t,q['trajectory_id'],e) for t in tasks for q in load(V1/'tool/scoring'/(t+'.json'))['queries'] for e in ('C','R')}
    assert len(raw)==16 and set(pairs)=={(*k,a) for k in grid for a in arms}
    reports={};refs={}
    for name,path in [('primary',V1/'tool/reference/labels.json'),('repeat',V1/'tool/reference/second_reading/labels.json')]:
        labels={(r['task_id'],r['trajectory_id'],r['endpoint']):r['state'] for r in load(path)['rows'] if r['task_id'] in tasks};refs[name]=sha(path);assert set(labels)==grid
        reports[name]={a:{'counts':counts([(pairs[k+(a,)]['state'],labels[k]) for k in sorted(grid)]),
                           'exact_all_states':sum(pairs[k+(a,)]['state']==labels[k] for k in grid),
                           'by_endpoint':{ep:counts([(pairs[k+(a,)]['state'],labels[k]) for k in sorted(grid) if k[2]==ep]) for ep in ('C','R')}} for a in arms}
        reports[name]['cases']=[{'task':k[0],'query':k[1],'endpoint':k[2],'reference':labels[k],'predictions':{a:pairs[k+(a,)]['state'] for a in arms}} for k in sorted(grid)]
    a=reports['primary']['branch'];b=reports['primary']['coverage'];diff=a['exact_all_states']-b['exact_all_states']
    statement=f"对实际换样的两道旧题，以相同强提示重新生成准则后评价原有的四条自然执行。按第一份参考，完整四状态一致数为分支选样 {a['exact_all_states']}/8、覆盖选样 {b['exact_all_states']}/8。两组分别漏判 {a['counts']['misses']}/{a['counts']['positives']}、{b['counts']['misses']}/{b['counts']['positives']}。其他二十题所选轨迹相同，在共享同一模型回执的设计下方法间差为零，未估计那些题的绝对准确率。"
    save(E/'comparison.json',{'old_tasks':16,'fresh_tasks':6,'changed_old_tasks':len(tasks),'changed_fresh_tasks':0,'logical_scored_cells':16,
         'exact_difference_in_rerun_subset':diff/8,'exact_difference_16_old_under_shared_receipt':diff/(16*4),
         'reference_hashes':refs,'prediction_lock':sha(E/'predictions.lock.json'),'analyses':reports,'report_text':statement})
if __name__=='__main__':main()
