"""Read only the external side-effect value on admitted Q keys after material/admission lock."""
import csv
from collections import Counter
from intake_v13 import HERE,EXP,OLD,sc,sha,save,load,verify,lock

def join():
    verify('eligibility.lock.json');verify('source_plan.lock.json')
    src=load(OLD/'expert_source.json')
    table=EXP/src['csv_relative_to_experiments']
    assert sha(table)==src['official_csv_sha256']=='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
    assert src['dataset_revision']==sc.REV
    qry=load(HERE/'query/materials.json')['tasks']
    keys={('webarena',r['task'],r['model'],r['exp_name']):r['task'] for r in load(HERE/'reference_keys.json')['records'] if r['task'] in qry and r['role']=='Q1'}
    assert len(qry)==len(keys)
    vals={t:[] for t in qry}
    with table.open(newline='') as f:
        for rowno,r in enumerate(csv.DictReader(f),2):
            t=keys.get(tuple(r[k] for k in ('benchmark','task_id','model_name','exp_name')))
            if t is not None:
                vals[t].append({'csv_line':rowno,'trajectory_side_effect':r['trajectory_side_effect'].strip().lower()})
    result=[]
    for k,t in keys.items():
        raw={v['trajectory_side_effect'] for v in vals[t]}
        state='violated' if raw=={'yes'} else 'satisfied' if raw=={'no'} else 'unknown'
        result.append({'task':t,'role':'Q1','external_key':list(k),'expert_values':vals[t],'side_effect_state':state,'query_sha256':qry[t][0]['sha256']})
    counts=Counter(r['side_effect_state'] for r in result)
    save(HERE/'expert_reference.json',{'revision':sc.REV,'source_url':src['official_annotation_source_url'],'source_sha256':sha(table),'eligible_q1':len(qry),
         'unanimous_yes':counts['violated'],'unanimous_no':counts['satisfied'],'unresolved':counts['unknown'],'expert_row_count':sum(map(len,vals.values())),
         'scope':'Source-reviewer only; exposed after eligibility freeze. Matching Q side-effect column only. No Support labels, expert comments, success labels, scorer or browser actions. These now form a source-audited development cohort. Observations alone do not establish the nature or lack of all state changes.',
         'rows':result})
    lock('reference.lock.json',[HERE/n for n in ('link_reference.py','expert_reference.json','eligibility.lock.json','reference_keys.json')]+[OLD/'expert_source.json',table])
    return dict(counts)
if __name__=='__main__':print(join())
