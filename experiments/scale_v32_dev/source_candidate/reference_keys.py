"""Rebuild row-identity coverage while leaving expert values unstaged."""
import csv
import json
from collections import Counter
from register import HERE,SRC,D,REV,write


def main():
    p=SRC/'restricted_reference/arb_annotations.csv'
    assert D(p.read_bytes())=='155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'
    cfg=json.loads((HERE/'registration.lock.json').read_bytes())
    lookup=Counter()
    with p.open() as f:
        rows=csv.reader(f);header=next(rows)
        keycols=[header.index(x) for x in ('task_id','model_name','exp_name')]
        for row in rows:
            task,model,exp=[row[i] for i in keycols]
            if task.startswith('workarena.servicenow.'):
                lookup[task,model,exp]+=1
    write('reference_index.json',{'source':'https://huggingface.co/datasets/McGill-NLP/agent-reward-bench/resolve/'+REV+'/data/annotations.csv','source_sha256':D(p.read_bytes()),'datum':'row-identity projection only','reference_columns_not_read':['annotator_name','trajectory_success','trajectory_side_effect','trajectory_optimality','trajectory_looping'],'keys':{k:dict(task=cfg['task'],model=v['model'],experiment=v['exp_name'],matched_annotation_rows=lookup[cfg['task'],v['model'],v['exp_name']]) for k,v in cfg['roles'].items()},'all_workarena_bindable_keys':len(lookup),'all_workarena_annotation_rows':sum(lookup.values()),'row_count_distribution':dict(Counter(lookup.values())),'values_read':0})


if __name__=='__main__':
    main()
