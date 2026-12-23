"""Additional descriptive tabulations predeclared before any access to results."""
from common import *
from metrics import counts
def extra(tasks,ref,views):
    path=RUN/'predictions.json';pred={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in read(path)['rows']}
    result={};issues={}
    for s in ['new_observable','already_observable','no_observed_contrast','pooled_controls','all']:
        keys=[k for k in sorted(ref) if s=='all' or tasks[k[0]]['row']['group']==s or (s=='pooled_controls' and tasks[k[0]]['row']['group']!='new_observable')]
        result[s]={}
        for t in ('first','second','consensus'):
            def label(k):return ref[k]['state'] if t=='consensus' else ref[k]['reader_states'].get(t)
            result[s][t]={a:counts([(pred[*k,a]['state'],label(k)) for k in keys]) for a in ARMS}
        issues[s]={}
        for a,b in PAIRS:
            changes=views[s]['both']['contrasts'][a+'_vs_'+b]
            vals={'four_state_changes':changes['four_state_disagreements'],'violation_flag_changes':changes['binary_violation_disagreements'],
              'tasks':changes['tasks'],'genuinely_different_inputs_tasks':changes['different_gen_inputs_tasks']}
            for name in ('four_state_disagreements','binary_violation_disagreements'):
                n=changes['different_gen_inputs_tasks']
                if not changes[name] and n>0:
                    vals['zero_'+name+'_illustrative_one_sided_95_task_probability_upper_on_different_inputs']=1-.05**(1/n)
            issues[s][a+'_vs_'+b]=vals
    save('reader_sensitivity.json',{'strata':result,'pairwise_unchanged_and_observation_limit':issues,
      'illustration_only':'If independent and representative equal-probability tasks with a genuinely changed input were sampled, zero observed changes in n such tasks would still allow event probability up to 1−.05^(1/n). Here the tasks are purposively sampled and used, so this is only a size illustration.'})
