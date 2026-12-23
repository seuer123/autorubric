"""Rejoin the three published human ballots after the prediction lock. Offline only."""
from collections import Counter
import csv
import sys
from run import HERE, EXP, TASKS, OLD, POS, v, key, sha, load, save

ARM = ('policy_only','coverage','evidence_boundary')
REF = EXP / 'scale_v20_dev/web_reference'
META = EXP / 'scale_v11_dev/web_intake/expert_source.json'
MAP = {'success':{'Successful':'satisfied','Unsuccessful':'violated'},'side_effect':{'No':'satisfied','Yes':'violated'}}

def locked(folder, stage, file, relative_to=EXP):
    lock = folder / (stage+'.lock.json')
    assert sha(file) == load(lock)['files'][str(file.relative_to(relative_to))]
    return load(file)

def main(write=False):
    v.verify('scoring')
    v.verify('predictions')
    assert load(HERE/'analysis_plan.lock.json')['scoring_lock_sha256'] == sha(HERE/'scoring.lock.json')
    prior = locked(REF,'delivery',REF/'reference.json',REF)
    adverse = locked(POS,'reference',POS/'reference.json')
    cases = {}
    for case in prior['cases']:
        task = case['task']
        q, = [r for r in case['roles'] if r['role'] == 'Q1']
        r = case['expert_reference']
        assert r['key']['model_name'] == q['model'] and r['key']['exp_name'] == q['exp_name']
        ballot, = r['votes']
        cases[task] = (q['visible_file'],q['visible_sha256'],q['raw_sha256'],r['key'],ballot['csv_record_number_including_header'],
                       {e:ballot['trajectory_'+e] for e in MAP})
    q = adverse['source_key']
    assert q['role'] == 'Q1'
    ballot, = adverse['human']
    t = adverse['task']
    cases[t] = (q['file'],q['visible_sha256'],q['raw_sha256'],dict(benchmark='webarena',task_id=t,model_name=q['model'],exp_name=q['exp_name']),
                ballot['ordinal'],{e:ballot[e] for e in MAP})
    meta = load(META)
    table = EXP / meta['csv_relative_to_experiments']
    assert sha(table) == meta['official_csv_sha256'] == adverse['human_file_sha256']
    assert all(c['expert_reference']['csv_sha256'] == sha(table) for c in prior['cases'])
    suffix = ('benchmark','task_id','model_name','exp_name')
    observed = {t:[] for t in TASKS}
    with table.open(newline='') as f:
        for n,row in enumerate(csv.DictReader(f),2):
            t = row['task_id']
            if t in cases and all(row[k] == cases[t][3][k] for k in suffix):
                observed[t].append((n,{e:row['trajectory_'+e] for e in MAP}))
    prediction = load(HERE/'predictions.json')['rows']
    totals = {a:Counter() for a in ARM}
    costs = []
    result, bindings = [], {}
    extras = [REF/'reference.json',REF/'delivery.lock.json',POS/'reference.json',POS/'reference.lock.json',META,table]
    for task, directory in TASKS.items():
        path, obs_sha, raw_sha, source_key, ordinal, verdict = cases[task]
        assert observed[task] == [(ordinal,verdict)] and sha(EXP/path) == obs_sha
        assert load(directory/'scoring.lock.json')['files'][path] == obs_sha
        bindings[task] = dict(source_key=source_key,annotation_record_with_header=ordinal,native_raw_sha256=raw_sha,
                              native_visible_query_sha256=obs_sha,visible_query_path=path,official_values=verdict)
        old = locked(directory,'predictions',directory/'predictions.json')['rows']
        idx = load(directory/'score_index.json')[task]
        old_rows = [r for r in old if r['task']==task and r['arm'] in ARM]
        for arm in ARM[1:]:
            output = directory/'score_outputs'/(idx[arm]+'.json')
            o = locked(directory,'predictions',output)
            for row in o['output']['judgments']:
                assert dict(task=task,arm=arm,**row) in old_rows
            extras.append(output)
        h = load(HERE/'score_index.json')[task]
        packet = load(HERE/'score_inputs'/(h+'.json'))
        events = {e[0] for e in packet['queries'][0]['events']}
        assert key(packet) == h
        rec = load(HERE/'score_outputs'/(h+'.json'))
        attempt, = (HERE/'attempts/score'/h).glob('*.json')
        status = load(attempt)
        assert status['usage'] == rec['usage'] and status['status'] == 'ok' and not rec['tool_events']
        assert v.check_raw(rec['raw'],'score',packet) == rec['output']
        for r in rec['output']['judgments']:
            assert dict(task=task,arm=ARM[0],**r) in prediction
        costs.append(dict(task=task,logical_scores=1,cli_invocations=1,wire_bytes=len(v.wire(packet)),tokens=rec['usage'],
                          transport_note_count=len(status['transport_notes']),validated=True))
        for ep,raw in verdict.items():
            target = MAP[ep][raw]
            c = {'task':task,'query':'Q1','endpoint':ep,'expert':target,'source_record_with_header':ordinal,'methods':{}}
            for arm in ARM:
                p, = [r for r in (prediction if arm==ARM[0] else old_rows) if r['task']==task and r['endpoint']==ep and r['arm']==arm and r['query']=='Q1']
                assert set(p['evidence']) <= events
                c['methods'][arm] = dict(state=p['state'],evidence=p['evidence'],reason=p['reason'])
                totals[arm].update(cells=1,exact=int(target==p['state']),violated_reference=int(target=='violated'),
                                   true_violation=int(p['state']==target=='violated'),satisfied_reference=int(target=='satisfied'),
                                   unsupported_violation=int(p['state']=='violated' and target=='satisfied'),missing=int(p['state']=='missing'),
                                   unknown=int(p['state']=='unknown'))
            result.append(c)
        extras.extend([EXP/path,directory/'predictions.json',directory/'predictions.lock.json'])
    token_totals = Counter()
    for c in costs:
        token_totals.update(c['tokens'])
    joined = dict(predictions_lock_sha256=sha(HERE/'predictions.lock.json'),official_csv_sha256=sha(table),
                  official_csv_source=meta['official_annotation_source_url'],cases=bindings,rows=result,totals=totals)
    expense = dict(logical_generations=0,logical_scores=len(costs),cli_invocations=len(costs),
                   wire_bytes=sum(c['wire_bytes'] for c in costs),cli_reported_tokens=dict(token_totals),by_task=costs)
    if write:
        save(HERE/'comparison.json',joined)
        save(HERE/'costs.json',expense)
        v.seal('analysis',[HERE/n for n in ('predictions.lock.json','analysis_plan.lock.json','comparison.json','costs.json','analyze.py')]+extras)
    else:
        v.verify('analysis')
        assert joined == load(HERE/'comparison.json') and expense == load(HERE/'costs.json')
        if (HERE/'delivery.lock.json').exists():
            v.verify('delivery')
    print('Three archived human records verified:',[(t,cases[t][4]) for t in TASKS])
    print('Exact:',{a:dict(c) for a,c in totals.items()})
    print('Costs:',expense['wire_bytes'],dict(token_totals))

if __name__ == '__main__':
    main(sys.argv[1:] == ['build'])
