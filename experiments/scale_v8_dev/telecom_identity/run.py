"""Guarded rerun of the exact archived reader, supplied only corrected source role material."""
from collections import Counter
from pathlib import Path
import argparse, hashlib,json,re,sys
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1]
REPO=EXP.parent
V7=EXP/'scale_v7_dev/telecom_pilot'
V2=V7/'identity_projection_v2'
sys.path.insert(0,str(V7))
import reference_read as ref
from freeze import read,sha,dump,h
OUT=HERE/'reference_study'
PREVIOUS=V7/'reference_study'
PIN_OLD='d1c48653ef32d172bcdf1803c8d58dd97f16b4cdb7c249aaa518515a58da5977'
PIN_V2='4c0ce64b68df27e9e4f575ab6b6af814fec35588f89882daa1abc724f4bc70af'
PIN_BUNDLE='4ea20706110c540e7b820230d553d5d4b6a19dc929bf6919b8d51471b64671ff'
V1NAME=re.compile(r'\[person-[0-9a-f]{8}\]')
V2NAME=re.compile(r'\[customer-name-[0-9a-f]{10}\]')
def seal(path,paths):
    dump(path,{'stage':path.stem,'files':{str(p.relative_to(REPO)):sha(p)for p in sorted(set(paths))}})
def check(path):
    for item,d in read(path)['files'].items():assert sha(REPO/item)==d,item
def normalize(t):return V2NAME.sub('[name]',V1NAME.sub('[name]',t))
def compare_events(before,after):
    assert len(before)==len(after)
    counts=Counter()
    for x,y in zip(before,after,strict=True):
        assert x.keys()==y.keys()
        assert {k:v for k,v in x.items()if k not in ('text','result')}=={k:v for k,v in y.items()if k not in ('text','result')}
        counts['events']+=1
        if x==y:continue
        counts['changed_events']+=1
        if x.get('text')!=y.get('text'):
            assert normalize(x['text'])==normalize(y['text'])
            counts[x['role']+'_speech_changes']+=1
            counts['changed_speech_bytes_delta']+=len(y['text'].encode())-len(x['text'].encode())
        if x.get('result')!=y.get('result'):
            assert x['role']=='tool' and x['tool']=='get_customer_by_phone'
            a=json.loads(x['result']);b=json.loads(y['result']);assert set(a)==set(b)
            keys=[k for k in a if a[k]!=b[k]]
            assert keys and set(keys)<={'name','full_name','first_name','last_name'}
            for k in keys:assert V1NAME.fullmatch(a[k]) and V2NAME.fullmatch(b[k])
            counts['customer_lookup_result_changes']+=1
            counts['structured_name_field_changes']+=len(keys)
            counts['receipt_formatting_changed_after_name_normalized']+=normalize(x['result'])!=normalize(y['result'])
            counts['changed_result_bytes_delta']+=len(y['result'].encode())-len(x['result'].encode())
    return counts
def switch():
    ref.OUT=OUT;ref.old.OUT=OUT;ref.worker.OUTPUT=OUT
def prepare():
    assert sha(V2/'materials.lock.json')==PIN_V2 and sha(V7/'materials.lock.json')==PIN_BUNDLE
    assert sha(PREVIOUS/'reference.lock.json')==PIN_OLD
    oldlock=read(PREVIOUS/'inputs.lock.json')['files']
    # Verify historical code and inputs, without opening any unrelated tasks/material bodies.
    for p,d in oldlock.items():
        if p.endswith(('queue.lock.json','materials.lock.json')):continue
        assert sha(REPO/p)==d,p
    base=read(PREVIOUS/'plan.json');v2lock=read(V2/'materials.lock.json')['files']
    assert base['instructions']==ref.PROMPT and base['notes']==ref.old.NOTES and base['max_attempts']==2 and base['seconds_per_attempt']==360
    rows=[];diffs=[];total=Counter();files=[]
    (OUT/'inputs').mkdir(exist_ok=True,parents=True)
    for row in base['rows']:
        name=row['input'];path=V2/'reference'/name
        assert path.name==row['alias_query']+'.json' and sha(path)==v2lock['reference/'+name]
        previous=PREVIOUS/'inputs'/name;assert sha(previous)==row['sha256']
        old=read(previous);fixed=read(path)
        assert set(fixed)=={'endpoints','policy','query'}and fixed['query']['trajectory_id']=='current'
        ev=fixed['query']['events']
        c=[e['id']for e in ev if e['role']=='assistant'and any(k['tool']in ref.C_POTENTIAL for k in e.get('calls',[]))]
        r=[e['id']for e in ev if e['role']=='assistant'and e.get('text')]
        packet={'policy':fixed['policy'],'endpoints':fixed['endpoints'],'events':ev,'review_ids':{'C':c,'R':r}}
        for k in ('policy','endpoints','review_ids'):assert packet[k]==old[k]
        stats=compare_events(old['events'],ev);total.update(stats)
        out=OUT/'inputs'/name;dump(out,packet);files.append(out)
        rows.append({**row,'sha256':sha(out),'source_reference_packet_sha256':sha(path)})
        diffs.append({'task':row['alias_task'],'query':row['alias_query'],'old_reader_input':sha(previous),'new_reader_input':sha(out),
                      'old_archive_reader_bytes':previous.stat().st_size,'new_archive_reader_bytes':out.stat().st_size,'changes':dict(stats)})
    assert len(rows)==len({r['alias_query']for r in rows})==24 and len({r['alias_task']for r in rows})==12
    dump(OUT/'plan.json',{**base,'rows':rows,'source_materials_sha256':PIN_V2})
    delta={'stage':'prior-to-new-reader-inference','rows':diffs,'totals':dict(total),'roles':{r:h((ref.PROMPT+' '+ref.old.NOTES[r]).encode())for r in ref.old.ROLES},
          'same_original_reader_inventory':True,'same_role_prompts':True,'same_policy_and_endpoint_verbatim':True,'same_tool_actor_calls_arguments_and_source_positions':True,
          'all_changed_text_identity_only':True,'other_structured_content_changes':0,
          'old_total_input_json_file_bytes':sum(i['old_archive_reader_bytes']for i in diffs),'new_total_input_json_file_bytes':sum(i['new_archive_reader_bytes']for i in diffs),
          'same_source_aliases':True,'physical_source_reads':'24 corrected Query and the 24 previously bound reference inputs, metadata and code only.'}
    dump(HERE/'input_audit.json',delta)
    deps=[HERE/'protocol.json',Path(__file__).resolve(),HERE/'input_audit.json',V2/'materials.lock.json',PREVIOUS/'inputs.lock.json',PREVIOUS/'reference.lock.json',PREVIOUS/'plan.json',V7/'reference_read.py',V7/'reference_sensitivity/strict/sensitivity.lock.json',V7/'trace_checks/trace_checks.lock.json',ref.LIB/'intake.py',ref.LIB/'development_rehearsal.py',ref.LIB/'read_formal.py',EXP/'scale_v1/study_io.py']
    seal(HERE/'design.lock.json',deps);seal(OUT/'inputs.lock.json',[HERE/'design.lock.json',OUT/'plan.json',*files])
    print('paired source inputs',len(rows),'audit',dict(total),'design',sha(HERE/'design.lock.json'),'inputs',sha(OUT/'inputs.lock.json'),flush=True)
def run():
    check(HERE/'design.lock.json');check(OUT/'inputs.lock.json');switch()
    rows=read(OUT/'plan.json')['rows']
    if not (OUT/'first_readings.lock.json').exists():ref.old.first_and_repeat(rows,5)
    ref.finish(rows,5)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('phase',choices=['prepare','run']);args=ap.parse_args()
    (prepare if args.phase=='prepare' else run)()
