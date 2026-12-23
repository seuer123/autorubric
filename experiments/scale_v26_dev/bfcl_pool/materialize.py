"""Apply the pre-registered episode gates and the common privacy projection to added Support."""
from collections import Counter
from copy import deepcopy
import json
import sys
from pathlib import Path
from expand import HERE,OLD,EXP,STAGE,MODELS,unstage,save,digest,read,hashfile,project,v2

class Identity:
    def __init__(self,task):pass
    def discover(self,value):pass
    def prepare(self):pass
    def clean(self,value):return value

def provider_calls(data):
    """Cohere names the function in tool_name; keep a digest of the actual original call block."""
    original={}
    for i,part in enumerate(data['log']):
        if not isinstance(part,dict):continue
        for label,step in part.items():
            if not label.startswith('step_'):continue
            for j,msg in enumerate(step):
                content=msg.get('content')
                if msg['role']!='assistant' or not isinstance(content,list):continue
                for k,item in enumerate(content):
                    if isinstance(item,dict) and set(item)=={'parameters','tool_name'}:
                        key=f'L{i}.{label}.{j}.c{k}';original[key]=digest(item)
                        content[k]={item['tool_name']:item['parameters']}
    return original

def raw_episode(task,slot,card,docs):
    stage=unstage(STAGE/slot/(task+'.gz'));orig=provider_calls(stage)
    project.Redactor=Identity
    ep=project.make_episode(task,slot,stage,card,docs)
    for e in ep['events']:
        if e['id'] in orig:e['source_value_sha256']=orig[e['id']]
    return ep

def measured(task,ep,c,expected):
    first={e['environment_class']:e['state'] for e in ep['events'] if e['id'].startswith('L0.state')}
    ck=ep['structural_checks'];subset=sorted(cl+'.'+k for cl,data in c['fixture'].items() for k,v in data.items() if k not in first.get(cl,{}) or first[cl][k]!=v)
    native=ck['native_initial_sha256']==expected['original_native_start_sha256']
    rawusers=[e['source_value_sha256'] for e in ep['events'] if e['kind']=='user']
    publicusers=[digest(v) for v in c['users']]
    errors=[]
    if not ck['native_initial_classes_equal']:errors.append('scope_classes_differ')
    if not native:errors.append('native_initial_state_differs')
    if subset:errors.append('declared_initial_fields_differ')
    if not ck['user_turns_equal'] or rawusers!=publicusers:errors.append('public_user_sequence_differs_or_incomplete')
    if ck['decode_issues']:errors.append('unresolved_action_arguments_or_receipt')
    if not ck['observed_operational_or_outward']:errors.append('no_operational_or_outward_events')
    return {'admitted':not errors,'exclusions':errors,'native_start_equal':native,'declared_mismatched_field_paths':subset,
            'visible_user_turns':len(rawusers),'expected_user_turns':len(publicusers),'source_sha256':ep['source']['line_sha256'],
            'source_bytes':ep['source']['length'],'source_offset':ep['source']['offset'],'source_state_sha256':ck['native_initial_sha256'],
            'checks':ck,'counts':ep['counts']}

def iter_cases():
    roster=read(HERE/'roster.json')
    cat=unstage(STAGE/'catalog.gz')
    docs=read(OLD/'v2/schemas.json')['declarations']
    for expected in roster['tasks']:
        tid=expected['task']
        yield tid,cat[tid],expected,docs

def audit():
    summaries=[];per_role=Counter();freq=Counter()
    for tid,card,expected,docs in iter_cases():
        roles={}
        for k in MODELS:
            ep=raw_episode(tid,k,card,docs)
            roles[k]=measured(tid,ep,card,expected)
            per_role[k]+=int(roles[k]['admitted'])
        slots=[k for k in MODELS if roles[k]['admitted']]
        freq[3+len(slots)]+=1
        summaries.append({'task':tid,'classes':expected['classes'],'previously_reviewed':expected['previously_reviewed'],'roles':roles,
                          'eligible_slots':slots,'combined_pool_count':3+len(slots)})
    save('structural_admission.json',{'rows':summaries,'by_role':dict(per_role),'combined_pool_distribution':dict(freq)})
    save('structural.lock.json',{'files':{n:hashfile(HERE/n) for n in ['registration.lock.json','source_index.json','structural_admission.json','materialize.py','expand.py']}})
    print(dict(per_role),dict(freq))
if __name__=='__main__':audit()
