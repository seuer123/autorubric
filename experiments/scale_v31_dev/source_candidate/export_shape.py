"""Verify the renderer-level meaning of the inner evaluation summaries; no grade values or message text read."""
from pathlib import Path
import json
from collections import Counter
from catalog import HERE,EXP,REG,C,REPO,RAW,D,source,space,endvalue,field_offsets,val

def run():
    evidence=json.loads((HERE/'evidence.json').read_bytes())
    b=source('web/leaderboard/public/build-trajectories/rel007.json')
    assert D(b)==evidence['sources']['web/leaderboard/public/build-trajectories/rel007.json']['sha256']
    fs,_=field_offsets(b,0); i=space(b,fs['eval_tasks'][0]+1)
    shapes=Counter();target_rows=0
    while b[i]!=93:
        assert b[i]==91; j=space(b,i+1); spans=[]
        while b[j]!=93:
            end=endvalue(b,j);spans.append((j,end));j=space(b,end)
            if b[j]==44:j=space(b,j+1)
        kinds=[]
        for a,z in spans:
            c=b[a:a+1]
            kind={b'"':'str',b'[':'array',b'{':'object',b't':'bool',b'f':'bool',b'n':'null'}.get(c,'number')
            kinds.append(kind)
        # Read only the task identifier of rows with [identifier, ...]. Never inspect grade values.
        if spans and kinds[0] in {'number','str'}:
            if str(val(b,spans[0]))==REG['chosen_only']:target_rows+=1
        shapes[tuple(kinds)]+=1
        i=space(b,j+1)
        if b[i]==44:i=space(b,i+1)
    protected=json.loads((EXP/'scale_v6_dev/prospective/queue.lock.json').read_bytes())['held_out_metadata_only']
    ids=sorted(row['source_task'] for row in protected)
    assert len(ids)==38 and 'tau-retail-114' in ids and 'tau-retail-120' not in ids
    three=json.loads((EXP/'scale_v8_dev/airline_retail_inventory/conclusions.json').read_bytes())['summary']
    o={'chosen_id':'120','witness_role':'single already preregistered retail outer archival schema only','example_eval_tasks_row_shapes':[{'types':list(k),'count':v} for k,v in shapes.items()],'chosen_task_summary_rows_if_first_column_task_id':target_rows,'protected_original_ids_never_opened':ids,'current_tau_repo_commit_equal_to_v8':REG['tau_current_commit'],'v8_retail_same_source':{k:v for k,v in three['retail'].items() if k in ['tasks','verified_4S2Q','newly_admissible_independent_scenarios']},'excluded_plus_ids':evidence['task_catalog']['uninspected_ids'],'official_grade_values_decoded':0}
    raw=(json.dumps(o,indent=2)+'\n').encode();p=HERE/'export_shape.json'
    if p.exists():assert p.read_bytes()==raw
    else:p.write_bytes(raw)
    print(o['example_eval_tasks_row_shapes'],target_rows)
if __name__=='__main__':run()
