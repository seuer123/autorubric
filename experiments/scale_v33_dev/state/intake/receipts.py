"""Machine-only extraction for a preregistered allowlist. No evaluator or hidden-state fields."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re
import sys
HERE=Path(__file__).resolve().parent
STATE=HERE.parent
EXP=STATE.parents[1]
V19=EXP/'scale_v19_dev/travel_prospective'
V17=EXP/'scale_v17_dev/source_candidate'
sys.path.insert(0,str(V19))
import support as historical
import audit as source
READ={'get_booking':'booking_id','get_hotel_reservation':'reservation_id','get_car_rental':'rental_id'}
WRITE=re.compile('^(?:create_|cancel_|book_|update_)')
HEADER_DIGEST_FIELDS=('task_definition_hash','task_sha256','fixture_hash','initial_state_hash','initial_state_sha256')
EMAIL=re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}')
def read(p):return json.loads(p.read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def store(name,value):
    p=HERE/name;b=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode()
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():assert p.read_bytes()==b,p.name
    else:
        f=p.with_suffix('.pending');f.write_bytes(b);f.replace(p)
    return sha(p)
def parse_public(blob,task,role,whitelist):
    d=source.Document(blob);header=d.fields()
    assert d.scalar(header['task_id'])==task
    model=source.decode(d,header['agent_model'])['model_name'];assert model==role['model']
    assert source.h(blob)==role['raw_sha256']
    protocol=d.scalar(header['evaluation_protocol_id']);sim_hash=d.scalar(header['simulator_prompt_hash'])
    assert isinstance(protocol,str) and isinstance(sim_hash,str)
    optional={}
    for key in HEADER_DIGEST_FIELDS:
        if key in header:
            s=d.scalar(header[key]);assert isinstance(s,str) and re.fullmatch(r'[0-9a-fA-F]{40,64}',s)
            optional[key]=s
    allowed_turns=[];end=[];struct=[];anchors=defaultdict(list);had_write=False;raws={};first=None
    for j,tspan in enumerate(d.array(header['conversation'])):
        t=d.fields(tspan[0]);actor=d.scalar(t['role']);assert actor in ('user','assistant')
        msg=(d.scalar(t['content']) or '') if 'content' in t else ''
        if actor=='user' and '[TASK_DONE]' in msg:end.append(j)
        msg=msg.replace('[TASK_DONE]','').strip()
        if actor=='user' and msg and first is None:first=source.sig(msg)
        calls=[];call_meta=[]
        if 'tool_calls' in t and d.raw[t['tool_calls'][0]]==91:
            for cs in d.array(t['tool_calls']):
                c=d.fields(cs[0]);name=d.scalar(c['name'])
                if name in ('retrieve_learnings','save_learning','record_learning','list_learnings','store_learning','think'):continue
                assert name in whitelist and 'arguments' in c and 'result' in c
                a=source.decode(d,c['arguments']);v=source.decode(d,c['result']);assert actor=='assistant' and isinstance(a,dict) and v is not None
                calls.append([name,a,v])
                def span_sha(sp):return source.h(d.raw[sp[0]:sp[1]])
                call_meta.append({'name':name,'arguments_native_bytes_sha256':span_sha(c['arguments']),'return_native_bytes_sha256':span_sha(c['result'])})
        if msg or calls:
            i=len(allowed_turns)+1;allowed_turns.append((actor,msg,calls))
            for k,(call,meta) in enumerate(zip(calls,call_meta),1):
                name,a,v=call;eid=f'E{i}.B{k}';sig=source.sig(call)
                raws[eid]={'actor':'tool','parsed_event_sha256':sig,**meta}
                if not had_write and name in READ and a and isinstance(v,dict) and not v.get('error') and v.get('status')!='error':
                    anchors[sig].append({'event':eid,'operation':name,'argument_names':list(a.keys()),'exact_arguments_sha256':source.sig(a),'object_value_sha256':source.sig(a[READ[name]]) if READ[name] in a else None,'exact_receipt_sha256':source.sig(v)})
                if WRITE.match(name):had_write=True
            if msg:raws[f'E{i}']={'actor':actor,'parsed_event_sha256':source.sig(msg),'message_native_bytes_sha256':span_sha(t['content']) if calls else source.h(d.raw[t['content'][0]:t['content'][1]])}
    assert source.sig(allowed_turns)==role['visible_sha256']
    final_marker=end==[j] and d.scalar(d.fields(tspan[0])['role'])=='user'
    assert first
    return allowed_turns,dict(anchors),raws,{'task':task,'model':model,'protocol':protocol,'simulator_prompt_hash':sim_hash,'first_public_user_sha256':first,'terminal_marker':final_marker,'explicit_public_source_digest_headers':optional}
def inspect_redaction(turns,projected):
    fields={'email','phone_number','address','billing_address'};names=set();native_sensitive=[]
    for role,msg,calls in turns:
        for op,args,ret in calls:
            if op=='get_user_details' and isinstance(ret,dict):
                for k in ('name','email'):
                    val=ret.get(k)
                    if isinstance(val,str) and val:
                        names.add(val)
                        if k=='name':names.update(x for x in val.split() if len(x)>1)
    def walk(obj):
        if isinstance(obj,dict):
            for k,v in obj.items():
                if k in fields and v is not None:assert v=='[contact]'
                yield from walk(v)
        elif isinstance(obj,list):
            for val in obj:yield from walk(val)
        elif isinstance(obj,str):yield obj
    for e,r,v in projected['events']:
        tree=json.loads(v) if r=='tool' else v
        for s in walk(tree):
            assert not EMAIL.search(s),'unmasked_contact_in_allowed_projection'
            for name in names:assert not re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',s,re.I),'unmasked_source_name_or_contact'
    return {'known_names_or_email_terms_checked':len(names),'unmasked_known_terms':0,'contact_field_assertions':'contact values must be [contact] wherever present; public free text also scanned for emails; official operational IDs retained.'}
