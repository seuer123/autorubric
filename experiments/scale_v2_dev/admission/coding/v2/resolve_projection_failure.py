"""Record only structural failure categories for inconclusive single Support objects; no task labels."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
from audit_increment import HERE,LIMIT,Bounded,counts,original,put,read,sha
from project_json import Document
from acquire_native import events


def inspect(net,obj):
    u=obj['source'];net.allowed={u:obj['indexed_native_bytes']}
    _,raw=net.fetch(u);d=Document(raw);top=d.fields();info=d.fields(top['info'][0])
    a,b=top['messages'];es,drop,unknown=events(json.loads(raw[a:b]));c=collections.Counter(e['kind'] for e in es)
    structural={'source':u,'native_bytes':len(raw),'native_sha256':hashlib.sha256(raw).hexdigest(),
        'declared_submission_field':'submission' in info,'unhandled_shapes_count':len(unknown),
        'user_event_count':c['user'],'assistant_action_count':c['action'],'tool_observation_count':c['tool']+c['observation'],
        'drop_count_typed_internal_blocks':drop.get('typed_reasoning',0)}
    positive=structural['user_event_count']>0 and structural['assistant_action_count']>0 and structural['tool_observation_count']>0
    if not positive and not unknown:structural['conclusion']='confirmed_no_required_visible_execution_in_this_published_record'
    elif not structural['declared_submission_field']:structural['conclusion']='confirmed_missing_required_submission_field'
    else:structural['conclusion']='unresolved_projection'
    return structural


def run():
    original10=read(HERE.parent/'case_audit.json')['rows']
    initial=read(HERE/'incremental_case_audit.json')['rows'];before=read(HERE/'summary.json')
    network=Bounded();initial_bytes=before['additional_body_bytes'];diag=[]
    for row in initial:
        if row['technical_status']!='pending_evidence':continue
        pending=[x for x in row['records'] if x['role']=='support' and x.get('structure')=='failed' and x.get('error_type')=='ValueError']
        if len(pending)!=1:continue
        obj=pending[0]
        if initial_bytes+network.bytes+obj['indexed_native_bytes']>LIMIT:continue
        try:result=inspect(network,obj)
        except (ValueError,OSError,KeyError):continue
        result.update(task_id=row['task_id'],record=obj['record'])
        diag.append(result)
        if result['conclusion'].startswith('confirmed_') and row['indexed_support_run_count']==4 and len(row['usable_support_ids'])==3:
            row.update(technical_status='excluded',full_formal_admission='excluded',reason='one_of_four_designated_support_records_has_no_qualifying_visible_structure',
                       followup_evidence=result)
    put('projection_followup.json',{'bytes':network.bytes,'result_bodies_read':0,'records':diag})
    put('incremental_final_cases.json',{'rank_start':11,'rank_end':30,'rows':initial})
    ev=read(HERE.parent/'admission_evidence.json')['rows']
    new=[]
    for r in initial:
        excluded=r['technical_status']=='excluded'
        new.append({'domain':'coding','id':r['task_id'],'structural_status':'exclude' if excluded else 'pending',
                    'reason_code':'insufficient_independent_traces' if excluded else 'pending_review','audit_sha256':original.obj_sha(r)})
    put('incremental_final_admission_evidence.json',{'rows':new})
    put('cumulative_final_admission_evidence.json',{'rows':ev+new})
    allrows=original10+initial
    stats={'ranks_11_30':counts(initial),'ranks_1_30_reusing_previous_10':counts(allrows),
           'additional_bytes_all_checks':initial_bytes+network.bytes,'additional_byte_cap':LIMIT,
           'additional_requests_including_followup':dict(collections.Counter(before['additional_requests'])+network.count),
           'first_pass_summary_sha256':sha(HERE/'summary.json'),'ranked_retrieval_order_sha256':sha(HERE/'incremental_case_audit.json'),
           'followup_sha256':sha(HERE/'projection_followup.json'),'reference_report_bodies_read':0,'raw_trajectory_or_patch_files_saved':0,
           'formula':'Complete structural groups require four distinct candidate histories with observable action and response, independent from two Query, official report HEAD and exact patch digest. Other semantic properties were not tested.'}
    assert stats['additional_bytes_all_checks']<=LIMIT and len(new)==20 and len(allrows)==30
    put('final_summary.json',stats)
    print(diag and [(r['task_id'],r['record'],r['conclusion'],r['assistant_action_count'],r['tool_observation_count']) for r in diag],stats['additional_bytes_all_checks'])
if __name__=='__main__':run()
