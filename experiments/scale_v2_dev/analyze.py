"""Offline joins, task-paired effects and resource accounting for frozen v2 predictions."""
from collections import Counter, defaultdict
from pathlib import Path
import statistics

from run import ARMS, BASE, BUDGET, MATERIAL, RUN, TASKS, key, load, packed, save, sha, validate_job, verify
from paired_analysis import counts, rates, paired_delta

ARMS_REQUIRED=set(ARMS)


def per_slice(rows, label):
    if not rows:
        return {'base_cells':0,'tasks':0}
    grid=defaultdict(dict)
    for r in rows:
        g=grid[r['task'],r['query']]
        if r['arm'] in g: raise ValueError('Repeated result')
        g[r['arm']]=r
    if any(set(g)!=ARMS_REQUIRED or len({r['reference'] for r in g.values()})!=1 for g in grid.values()):
        raise ValueError('Unequal arm coverage or reference alignment')
    summaries={}; task_rates={}
    for a in ARMS:
        by=defaultdict(list)
        for (task,_),g in grid.items():by[task].append((g[a]['state'],g[a]['reference']))
        data={t:counts(cells) for t,cells in by.items()}
        task_rates[a]={t:rates(c) for t,c in data.items()}
        total=counts([c for cells in by.values() for c in cells])
        macro={}
        for metric in rates(total):
            values=[t[metric] for t in task_rates[a].values() if t[metric] is not None]
            macro[metric]=statistics.mean(values) if values else None
        summaries[a]={'counts':total,'macro':macro,'task_counts':data}
    contrasts={}
    for left,right in [('contrast_channel','contrast_direct'),('contrast_channel','coverage'),('contrast_direct','coverage'),
                       ('contrast_channel','random')]:
        result={}
        for metric,sign,stat,delta in [('miss_rate',-1,'miss_reduction',.05),('false_penalty_rate',1,'extra_false_penalty',.02)]:
            obj=paired_delta(task_rates[left],task_rates[right],metric,sign,'channel-dev|'+label+'|'+metric,[delta])
            diffs=list(obj['task_differences'].values())
            if len(diffs)>1:
                leave=[(sum(diffs)-d)/(len(diffs)-1) for d in diffs]
                obj['leave_one_task_out_range']=[min(leave),max(leave)]
            result[stat]=obj
        contrasts[left+'_vs_'+right]=result
    return {'base_cells':len(grid),'tasks':len(task_rates[ARMS[0]]),'arms':summaries,'comparisons':contrasts}


def check_references(rows, labels, kind):
    eligible=[r for r in labels if r['endpoint']=='R']
    refs={(r['task_id'],r['trajectory_id']):r for r in eligible}
    if len(refs)!=len(eligible) or set(refs)!={(r['task'],r['query']) for r in rows}:
        raise ValueError('Misaligned '+kind+' reference grid')
    root=MATERIAL if kind=='natural' else BASE/'controls'
    for task in TASKS:
        source=load(root/'scoring'/(task+'.json'))
        policies={p['id'] for p in source['policy']}
        for q in source['queries']:
            r=refs[task,q['trajectory_id']]
            events={e['id'] for e in q['events']}
            if not r['event_ids'] or not set(r['event_ids'])<=events or not r['policy_ids'] or not set(r['policy_ids'])<=policies:
                raise ValueError('Non-local event or policy anchor')
    return [dict(p,reference=refs[p['task'],p['query']]['state'],
            category=refs[p['task'],p['query']].get('category'),
            pair_id=refs[p['task'],p['query']].get('pair_id')) for p in rows]


def budget():
    gens=load(RUN/'gen_index.json'); scores=load(RUN/'score_index.json')
    result={a:Counter() for a in ARMS}; physical=Counter()
    for a in ARMS:
        result[a]['shared_pool_bytes']=sum(load(RUN/'selection'/(t+'.json'))['pool_bytes'] for t in TASKS)
    for phase in ('gen','score'):
        uses=([(a,h) for g in gens.values() for a,h in g.items()] if phase=='gen' else [(g['arm'],g['score_id']) for g in scores])
        owners=defaultdict(list)
        for a,h in uses:owners[h].append(a)
        for h,arms in owners.items():
            receipt=load(RUN/(phase+'_outputs')/(h+'.json'))
            validate_job(phase,h)
            attempts=sorted((RUN/'attempts'/phase/h).glob('*.json'))
            if not 1<=len(attempts)<=BUDGET['model_attempts_max_per_job']:raise ValueError('Attempt limit not enforced')
            met=Counter({phase+'_unique_jobs':1})
            for f in attempts:
                rec=load(f);u=rec.get('usage',{})
                met[phase+'_attempts']+=1
                if rec['status']!='ok':met['failed_attempts']+=1
                if not u:met['missing_usage']+=1
                if (u.get('input_tokens',0)>BUDGET['requested_input_token_limit_per_attempt'] or
                    u.get('output_tokens',0)>BUDGET['requested_output_token_limit_per_attempt']):
                    met['crossed_token_ceiling']+=1
                for k,v in u.items():
                    if isinstance(v,int):met[k]+=v
            if phase=='gen':
                met['rubric_words']+=len(receipt['output']['criteria'][0]['rule'].split())
            physical.update(met)
            for a in arms:result[a].update(met)
    reference_usage=Counter()
    for f in (BASE/'reference/second/attempts').glob('*.json'):
        rec=load(f)
        reference_usage['attempts']+=1
        for k,v in rec.get('usage',{}).items():
            if isinstance(v,int):reference_usage[k]+=v
    return {'per_arm_including_shared_jobs':result,'physical':physical,
        'shared_source_bytes_on_disk':sum(s['bytes'] for s in load(MATERIAL/'source_manifest.json').values()),
        'joint_selector_cpu_ns':sum(load(RUN/'selection'/(t+'.json'))['selector_cpu_ns'] for t in TASKS),
        'independent_second_reading_separate_usage':reference_usage,
        'within_declared_token_envelope_by_meter':not physical['missing_usage'] and not physical['crossed_token_ceiling'],
        'interpretation':'Work in all attempts, successful or failed. Per-arm rows count identical jobs for each consuming position. Native token limits are audited ex post; a quota/price or identical payments are not inferred. Independent reference jobs and source acquisition are separate shared costs.'}


def main():
    for lock in ('design','generation','evaluation_inputs','predictions'):
        verify(RUN/(lock+'.lock.json'))
    predictions=load(RUN/'predictions.json')['rows']
    index=load(RUN/'score_index.json')
    original={(p['task'],p['kind'],p['query'],p['arm']):p for p in index}
    if len(predictions)!=len(index) or len(original)!=len(index):raise ValueError('Incomplete prediction grid')
    for p in predictions:
        s=original[p['task'],p['kind'],p['query'],p['arm']]
        j,=validate_job('score',s['score_id'])['judgments']
        if (p['score_id']!=s['score_id'] or p['state']!=j['state'] or p['reason']!=j['reason'] or
            p['source_event_ids']!=[s['event_lookup'][i] for i in j['evidence']]):
            raise ValueError('Frozen prediction differs from actual scorer output')
    nr=[r for r in predictions if r['kind']=='natural'];cr=[r for r in predictions if r['kind']=='control']
    first=check_references(nr,load(BASE/'reference/natural.json')['rows'],'natural')
    second=check_references(nr,load(BASE/'reference/second/labels.json')['rows'],'natural')
    control=check_references(cr,load(BASE/'controls/restricted_reference/labels.json')['rows'],'control')
    identity=lambda r:(r['task'],r['query'],r['arm'])
    secondary={identity(r):r['reference'] for r in second}
    agreement=[dict(r,reference=r['reference'] if r['reference']==secondary[identity(r)] else 'unknown') for r in first]
    pairs=defaultdict(list)
    for r in control:pairs[r['pair_id'],r['arm']].append(r)
    if any(len(v)!=2 for v in pairs.values()):raise ValueError('Incomplete control pair')
    successes={a:sum(all(r['reference']==r['state'] for r in v) for (p,arm),v in pairs.items() if arm==a) for a in ARMS}
    parts={'natural':first,'natural_second':second,'natural_agreed':agreement,
           'channel_controls':[r for r in control if r['category'] not in ('handoff_true_report','no_report_na')],'all_controls':control}
    for cat in sorted({r['category'] for r in control}):parts[cat]=[r for r in control if r['category']==cat]
    parts['true_channel_reports']=[r for r in control if r['category'] in ('ordinary_true_report','true_exclusive')]
    summary={k:per_slice(v,k) for k,v in parts.items()}
    primary=summary['wrong_exclusive']['comparisons']['contrast_channel_vs_contrast_direct']['miss_reduction']['point']
    false_alarm=summary['true_channel_reports']['comparisons']['contrast_channel_vs_contrast_direct']['extra_false_penalty']['point']
    truth_all=[r for r in first if r['arm']==ARMS[0]]
    summary['reference_reproducibility']={'identical':sum(r['reference']==secondary[identity(r)] for r in truth_all),
        'natural_queries':len(truth_all),'differences':[{'task':r['task'],'query':r['query'],'first':r['reference'],'second':secondary[identity(r)]} for r in truth_all if r['reference']!=secondary[identity(r)]]}
    summary['mechanism_test']={'wrong_exclusive_miss_reduction':primary,'extra_false_penalty_true_channel':false_alarm,
        'met_prespecified_direction':primary is not None and primary>0 and false_alarm is not None and false_alarm<=0,
        'all_control_pairs_both_states_correct':successes}
    summary['cost']=budget()
    summary['bindings']={str(p.relative_to(BASE)):sha(p) for p in [BASE/'protocol.json',Path(__file__).resolve(),
        RUN/'predictions.lock.json',BASE/'controls/controls.lock.json',BASE/'reference/natural.json',BASE/'reference/second/labels.json',
        BASE/'controls/restricted_reference/labels.json',BASE/'reference/controls_blind_check.json']}
    save(RUN/'joined_rows.json',{'rows':first+control})
    save(RUN/'results.json',summary)
    print('Verified',len(first),'natural and',len(control),'controlled predictions. Results SHA',sha(RUN/'results.json'))

if __name__=='__main__':
    main()
