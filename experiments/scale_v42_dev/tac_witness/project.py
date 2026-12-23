"""Export evidence about each structural native event without payload text or model thoughts."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from register import DIR, encoded, store, sha
from source import read, registry, REG

ACTIONS = {'message','run_ipython','run','browse_interactive','finish'}
OBSERVATIONS = {'run_ipython','run','browse'}

def projection(role, archive, compressed_hash, prompt):
    rows=[]; seen={}; anchors=[]; public_lines=[s.strip() for s in prompt.splitlines() if s.strip()]
    for event in archive:
        number=event['id']; assert number not in seen and (not seen or number>max(seen))
        row={'id':number, 'source_native':event['source']}; assert row['source_native'] in {'user','agent'}
        if 'action' in event:
            kind=event['action'];assert kind in ACTIONS
            row.update(event_type='action', kind=kind, argument_keys=sorted(event['args']))
            if kind=='message' and event['source']=='user':
                body=event['args']['content'];row.update(user_message_digest=sha(body.encode()), names_task_md='task.md' in body.lower())
            elif 'code' in event['args']:
                row['mentions_registered_task_filename']='task.md' in event['args']['code'].lower()
        else:
            kind=event['observation'];assert kind in OBSERVATIONS
            cause=event['cause'];assert seen[cause]['event_type']=='action'
            assert seen[cause]['kind']=={'browse':'browse_interactive','run_ipython':'run_ipython','run':'run'}[kind]
            body=event['content'];extra=event['extras'];raw=body.encode();assert raw
            row.update(event_type='observation',kind=kind,cause=cause,content_bytes=len(raw),content_sha256=sha(raw), native_extra_keys=sorted(extra))
            if isinstance(extra.get('error'),bool): row['browser_error_flag']=extra['error']
            if isinstance(extra.get('exit_code'),int): row['shell_exit_code']=extra['exit_code']
            positions=[];start=0
            for line in public_lines:
                at=body.find(line,start)
                if at<0: break
                positions.append([at,at+len(line)]);start=positions[-1][1]
            if len(positions)==len(public_lines):
                anchors.append({'receipt_id':number,'action_id':cause,'ordered_public_line_character_spans':positions})
        rows.append(row);seen[number]=row
    ops={r['id'] for r in rows if r['event_type']=='action' and r['kind'] not in ('message','finish')}
    causes=[r['cause'] for r in rows if r['event_type']=='observation']
    assert ops==set(causes) and len(causes)==len(ops)
    return {'role':role,'registered_git_blob':registry()['roles'][role]['blob'],'compressed_sha256':compressed_hash,'events':rows,'native_tool_pairs':len(causes), 'all_observed_tool_actions_have_exactly_one_bound_native_result':True,'observed_native_ids_missing_between_first_and_last':sorted(set(range(rows[0]['id'],rows[-1]['id']+1))-set(seen)),'last_id':rows[-1]['id'],'last_kind':rows[-1]['kind'], 'explicit_terminal_finish':rows[-1]['event_type']=='action' and rows[-1]['kind']=='finish','public_task_line_anchors':anchors}

def acquire():
    roster=registry(); prompt,ph=read('prompt'); assert len(prompt.encode())==roster['prompt']['size']
    roles=['S1','S2','S3']; out=[]
    with ThreadPoolExecutor(max_workers=3) as ex:
        jobs={s:ex.submit(read,s) for s in roles}
        for s in roles:
            tar,h=jobs[s].result();out.append(projection(s,tar,h,prompt))
    return {'registration_sha256':REG,'public_prompt':{'sha256':ph,'git_blob':roster['prompt']['blob'],'nonempty_line_sha256':[sha(s.strip().encode()) for s in prompt.splitlines() if s.strip()]},'support':out,'query_or_evaluation_bodies_read':0}

if __name__=='__main__':
    store(DIR/'support_structure.json',encoded(acquire()))
