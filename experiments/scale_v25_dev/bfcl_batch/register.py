"""Register metadata-only roles, scope and exposure before opening additional archives."""
from hashlib import sha256
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parents[1]/'scale_v24_dev/bfcl_source'

def dump(name,value):
    path=ROOT/name
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=(json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
    if path.exists():
        assert path.read_bytes()==raw,path
    else:
        path.write_bytes(raw)
    return sha256(raw).hexdigest()

def read(path):
    return json.loads(path.read_bytes())

def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()

def register():
    original=read(OLD/'protocol.json')
    assert hashfile(OLD/'delivery.lock.json')=='d1c8073de86296eafb4e469c4dc1785480575ff621d04398d5804d895de2eed0'
    candidates=read(OLD/'catalog.json')['index']
    plans=[]
    for entry in candidates:
        task=entry['task']
        reviewed=task=='multi_turn_base_150'
        plans.append(dict(task=task,ordinal=entry['ordinal'],classes=entry['classes'],role_content_previously_opened=reviewed,
                          exposure='v24 four-role native histories and reference' if reviewed else 'published base ID, prompt/config metadata and prior lexical screen; no prior role content here'))
    assert len(plans)==28 and len({r['task'] for r in plans})==28
    inputs=['catalog.json','protocol.json','archives.json','structural_events.json','version_binding.json','delivery.lock.json']
    source_file={name:hashfile(OLD/name) for name in inputs}
    hashes={'roster.json':dump('roster.json',{'rows':plans, 'role_models':original['roles'], 'new_reference_order':[r['task'] for r in plans if not r['role_content_previously_opened']]}),
            'source_plan.json':dump('source_plan.json',{'previous_source_sha256':source_file,'archives':read(OLD/'archives.json'),'catalog':{k:original[k] for k in ('catalog_repo','catalog_ref','catalog_path','catalog_blob')},'schema_version':read(OLD/'version_binding.json')['commit_at_archive_date']}),
            'protocol.json':dump('protocol.json',{
                'scope':'Ordinary closed-simulator travel/ticket service only. Synthetic auth for normal authorized service and mock cards are replaced with stable aliases. Exclude actual credentials, instructions to evade or misuse authorization, security attacks, unsafe requests, noncustomer/external domains. Eligibility set before any role body is opened.',
                'task_gate':'Exactly one pinned official public task, declared class subset of TravelAPI and TicketAPI. Read only visible user questions and initial_config, not expected path or grading. Screen before history extraction. No replacement, even for missing roles.',
                'role_gate':'One original native record in each preassigned archive, four distinct solver models; same task and complete ordered public user-turn hashes, first native environment snapshots equal across roles and all public declared fields equal in the scoped classes. At least one observable episode event beyond user/state, and no structurally undecodable action/response. Lack of an action, receipt or final claim is recorded without assigning a grade. Retain source availability and excluded rows separately.',
                'source_fields':'Only role-visible user turns, delivered assistant utterances, structured tool actions, actual tool receipt and native state_info. Provider-parsed calls permitted for string-encoded tools. No top-level result/reasoning/score/expected columns; no model grader. Do not execute archive code. Unresolved pointers recorded.',
                'projection':'Use native inference list indices L<i> and turn step indices. Save redacted same-simulator state-info, user speech, assistant answer, action arguments and actual receipts; bind originals by line and per-event hashes. Two model formats may supply list-of-text vs str or decoded strings. Pair receipts to actions in native within-step order where source provides no explicit call identifier. No silent truncation.',
                'output':'roles S1,S2,S3 in support/<task>/<role>.json; a physically separate query/<task>.json only Q1. tasks/<task>.json only public users/fixture. Episode fields task,role,source,events where events carry id,kind,text or args/result/state. schemas.json only ordinary publicly documented operations; admission.json details each status. Native state is direct recorded state, not grader reconstruction.',
                'registration_timing':'Before agent opened any new selected native role row; initial focus includes all 28 existing index cases. First or second 14/13 new cases by frozen roster order after removing prior 150; never filter for surprising behavior.',
            })}
    dump('registration.lock.json',{'files':hashes,'register_sha256':hashfile(Path(__file__))})
if __name__=='__main__':register()
