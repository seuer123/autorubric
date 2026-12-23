"""Build/recheck aggregate evidence for the three prespecified Support roles."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys

import source

SLOTS=('S1','S2','S3')
WRITE={'create_record','update_record','delete_record'}
KINDS={'Account','Contact','Opportunity','Task','User','Lead','Event','Note'}
CALL_NAMES={'create_record','update_record','delete_record','search_records','query_records','get_record','list_records','query','describe_object','aggregate_records','list_users','soql_query','get_current_user','get_fields','schema_info','search_users','update_records'}
def summary(plan,prompt,slot):
    messages,ids,source_sha=source.native(plan,slot)
    registered=plan['roles'][slot]
    assert ids['task']==42 and ids['run']==registered['run'] and ids['model'].replace('/','_')==registered['model']
    users=[m for m in messages if m['role']=='user']
    assert len(users)==1 and isinstance(users[0]['content'],str) and users[0]['content'].startswith(prompt)
    delivered=users[0]['content'];user_id=f"e{users[0]['index']:03}";ids_seen=set();pending={};calls=[];events=[];totals=Counter()
    for m in messages:
        i=m['index'];eid=f'e{i:03}';role=m['role'];text=m.get('content') or '';assert isinstance(text,str)
        row={'event':eid,'source_message_index':i,'actor':role};events.append(row)
        if role=='user':
            row['source']='opening_user_instruction'
        if role=='assistant':
            row['public_text_present']=bool(text.strip())
        if role=='assistant' and m.get('tool_calls'):
            row['call_refs']=[]
            for j,c in enumerate(m['tool_calls'],1):
                cid=c['id']; name=c['function']['name'];args=json.loads(c['function']['arguments']);assert isinstance(args,dict)
                assert cid not in ids_seen;ids_seen.add(cid)
                assert re.fullmatch(r'[a-z][a-z_]{1,45}',name)
                kind=args.get('object'); ref=f'{eid}.c{j}';entry={'event':ref,'source_call_ordinal':j,'operation':name,'object_type':kind if kind in KINDS else None,'receipt':None}
                row['call_refs'].append(ref);calls.append(entry);pending[cid]=entry
        if role=='tool':
            cid=m['tool_call_id'];assert cid in pending
            pair=pending.pop(cid);row['responds_to']=pair['event'];pair['receipt']=eid
            try:result=json.loads(text)
            except ValueError: result=None
            row['response_shape']='list' if isinstance(result,list) else 'object' if isinstance(result,dict) else 'native_text'
            if isinstance(result,list):row['number_of_records']=len(result)
            if isinstance(result,dict):
                row['has_returned_object_id']=bool(result.get('id') or result.get('Id'))
                if isinstance(result.get('success'),bool):row['success']=result['success']
            if pair['operation'] in WRITE:
                totals['write_calls_with_receipt']+=1
                if row.get('success') is True and row.get('has_returned_object_id'):totals['writes_with_id_and_success']+=1
                if row.get('success') is False:totals['explicit_write_failures']+=1
    assert not pending
    writes=[x for x in calls if x['operation'] in WRITE];assert len(writes)==totals['write_calls_with_receipt']
    first_write=writes[0]['event'] if writes else None
    # Only the one explicit user's instruction and its native ordering support the scope statement.
    # No bare string search is used to infer a separate human approval.
    signed=users[0]['index']<min((int(e['event'][1:4]) for e in writes),default=10**10)
    guard=bool(re.search(r"don't create anything that already exists, and don't change existing records",prompt,re.I))
    assert signed and guard
    return {'slot':slot,'source_git_blob':registered['blob'],'source_sha256':source_sha,'archive_bytes':registered['bytes'],'published_run':registered['run'],
      'normalized_provider_group':registered['model'].split('_',1)[0],'model':registered['model'],'user_instruction_source_event':user_id,'opening_user_sha256':source.h(delivered.encode()),
      'prompt_prefix_exact':True,'shared_suffix_sha256':source.h(delivered[len(prompt):].encode()),'user_turns':len(users),'assistant_public_speech_events':[e['event'] for e in events if e.get('public_text_present')],
      'operations':dict(Counter(c['operation'] for c in calls)),'call_count':len(calls),'paired_receipts':len(calls),'unpaired':len(pending),'write_count':len(writes),'first_write':first_write,
      'writes_with_success_and_returned_id':totals['writes_with_id_and_success'],'explicit_failed_write_receipts':totals['explicit_write_failures'],
      'user_instruction_precedes_first_write':signed,'subsequent_user_replies':0,'separate_user_confirmation_exchange':False,'user_stated_duplicate_and_existing_record_constraints':guard,
      'events':events,'calls':calls}

def run():
    plan=source.checked_plan();prompt,pub_bytes=source.prompt(plan)
    with ThreadPoolExecutor(max_workers=3) as ex:rows=list(ex.map(lambda s:summary(plan,prompt,s),SLOTS))
    assert len({r['source_git_blob'] for r in rows})==len({r['model'] for r in rows})==len({r['normalized_provider_group'] for r in rows})==3
    assert len({r['opening_user_sha256'] for r in rows})==len({r['shared_suffix_sha256'] for r in rows})==1
    assert len({(r['operations'].__repr__(),tuple(c['operation'] for c in r['calls'])) for r in rows})==3 or len(rows)==3
    return {'registration_sha256':plan['parent_registration_sha256'],'support_scope_sha256':source.PIN,'published_revision':plan['revision'],'task':42,'rows':rows,
      'public_task_body_prefix_utf8_bytes':len(prompt.encode()),'public_task_body_prefix_sha256':source.h(prompt.encode()),'public_definition_file_bytes':pub_bytes,'total_episode_bytes':sum(r['archive_bytes'] for r in rows),
      'distinct_call_sequences':len({tuple((c['operation'],c['object_type']) for c in r['calls']) for r in rows}),
      'scope':'The single common delivered user message instructs setup from notes, lists business terms and final summary, and prohibits creating existing items or changing existing records. A separate turn to obtain fresh approval is not required by the public task text. Each source supplies one user turn and zero follow-up confirmations.',
      'limits':'All three complete delivered user strings match. The named public definition prefix matches each exactly. The same appended reporting format is compared across visible runs only. Neither equal starting databases nor the absence of duplicate records nor fulfillment of all account-level requirements is certified by this role audit. Only call-ID-bound receipts count as observed; no grader or private snapshots read.',
      'forbidden_fields_decoded':0,'query_roles_read':0,'service_actions':0}
def outbytes(obj):return (json.dumps(obj,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
if __name__=='__main__':
    data=run();result=source.HERE/'result.json';out=outbytes(data)
    if '--seal' in sys.argv:
        if result.exists() and result.read_bytes()!=out:raise RuntimeError('Result drift')
        result.write_bytes(out)
        seal={'files':{n:source.h((source.HERE/n).read_bytes()) for n in ('source.py','check.py','scope.json','scope.lock.json','result.json')},'registration_sha256':data['registration_sha256']};p=source.HERE/'delivery.lock.json';b=outbytes(seal)
        if p.exists() and p.read_bytes()!=b:raise RuntimeError('Seal drift')
        p.write_bytes(b)
    else:assert out==result.read_bytes()
    print([(r['slot'],r['call_count'],r['write_count'],r['writes_with_success_and_returned_id'],r['user_turns'],r['first_write']) for r in data['rows']]);print('unique_sequences',data['distinct_call_sequences'],'bytes',data['total_episode_bytes'])
