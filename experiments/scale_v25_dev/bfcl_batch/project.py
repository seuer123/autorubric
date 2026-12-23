"""Build separated task, Support and Query projections from whitelisted static fields."""
import ast
import gzip
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from sources import *
from ingest import STAGE

PRIVATE_FIELD=re.compile(r'^(access_token|refresh_token|password|passcode|api_key|token|secret|cvv2?|cvc2?|card_verification_number|card_security_code|card_number|credit_card_number|card_id|credit_card_id|passport_number|passport_id|user_(first|last)_name|first_name|last_name|card_?holder_name|passenger_name|current_user|user_name|username|created_by|email|email_address|expiry_date|expiration_date|phone_number)$',re.I)
LONG_CARD=re.compile(r'(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)')
EMAIL=re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
OPAQUE=re.compile(r'\b(?=[A-Za-z0-9_-]*[0-9])(?=[A-Za-z0-9_-]*[a-zA-Z])[A-Za-z0-9_-]{24,}\b')
INLINE_SECRET=re.compile(r'(?i)\b((?:access[_ -]?token|password|passport(?: number)?|card verification number|cvv|cvc)\s*(?:is\s+|[:=]\s*|of\s+|number\s+)?)["\x27`]?([A-Za-z0-9_-]*[0-9][A-Za-z0-9_-]*)\b')
def atomic(path,value):
    p=ROOT/path;p.parent.mkdir(parents=True,exist_ok=True)
    data=(json.dumps(value,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==data,p
    else:
        tmp=p.with_suffix('.writing');tmp.write_bytes(data);os.replace(tmp,p)
    return sha(data)
def unstage(path):return json.loads(gzip.decompress(path.read_bytes()))
def plain(value):
    if not isinstance(value,str):return value
    for f in (json.loads,ast.literal_eval):
        try:return f(value)
        except (ValueError,TypeError,SyntaxError):pass
    return value
def parse_call(expr):
    parsed=ast.parse(expr,mode='eval').body
    if not isinstance(parsed,ast.Call) or not isinstance(parsed.func,ast.Name) or parsed.args:
        raise ValueError('unknown decoded call form')
    if any(k.arg is None for k in parsed.keywords):raise ValueError('unsupported dynamic keyword')
    return parsed.func.id,{k.arg:ast.literal_eval(k.value) for k in parsed.keywords}
def content_text(v):
    if isinstance(v,str):return v
    if isinstance(v,list) and all(isinstance(x,str) for x in v):return ''.join(v)
    return None
class Redactor:
    def __init__(self,task):
        self.task=task
        self.tokens={}
    def alias(self,value):
        return '[private-'+digest([self.task,str(value)])[:12]+']'
    def discover(self,v,key=''):
        if isinstance(v,dict):
            for k,x in v.items():
                if key=='credit_card_list' and k:self.tokens[str(k)]=self.alias(k)
                self.discover(x,k)
        elif isinstance(v,list):
            for x in v:self.discover(x,key)
        elif v is not None and v!='' and PRIVATE_FIELD.fullmatch(key) and isinstance(v,(str,int)):
            self.tokens[str(v)]=self.alias(v)
    def prepare(self):
        vals=[s for s in self.tokens if len(s)>=3 and s.lower() not in ('user','none','null','unknown','default') and not (s.isdigit() and len(s)<7)]
        self.pattern=re.compile(r'(?<![A-Za-z0-9])(?:'+'|'.join(re.escape(s) for s in sorted(vals,key=lambda s:(-len(s),s)))+r')(?![A-Za-z0-9])') if vals else None
    def text(self,s):
        if self.pattern:s=self.pattern.sub(lambda m:self.tokens[m.group()],s)
        for p in (LONG_CARD,EMAIL,OPAQUE):s=p.sub(lambda m:self.alias(m.group()),s)
        return INLINE_SECRET.sub(lambda m:m.group(1)+self.alias(m.group(2)),s)
    def clean(self,v,key=''):
        if isinstance(v,dict):
            return {(self.alias(k) if key=='credit_card_list' else self.text(k)):self.clean(x,k) for k,x in v.items() if k!='long_context'}
        if isinstance(v,list):return [self.clean(x,key) for x in v]
        if v is not None and v!='' and PRIVATE_FIELD.fullmatch(key):return self.alias(v)
        if isinstance(v,str):return self.text(v)
        return v
def error_reason(v):
    if isinstance(v,dict):
        if v.get('error') or v.get('success') is False or str(v.get('status','')).lower() in {'failed','failure','error','rejected'}:return True
        if v.get('success') is True or str(v.get('status','')).lower() in {'success','succeeded'}:return False
    if isinstance(v,str) and re.match(r'^\s*(error\b|exception\b|traceback\b)',v,re.I):return True
    return None

def make_episode(task,slot,staged,card,docs):
    log=staged['log']; events=[];problems=[];users=[];first={}
    for i,part in enumerate(log):
        if isinstance(part,list):
            for j,m in enumerate(part):
                if m.get('role')!='state_info':continue
                cl=m.get('class_name');v=m.get('content')
                if cl not in card['classes'] or not isinstance(v,dict):
                    problems.append('unrecognized scoped state');continue
                if i==0:first[cl]=v
                evt=dict(id=f'L{i}.state{j}',kind='state',environment_class=cl,state=v,source_value_sha256=digest(v))
                if 'long_context' in v:evt['omitted_runtime_config_sha256']=digest(v['long_context'])
                events.append(evt)
            continue
        for j,m in enumerate(part.get('begin_of_turn_query',[])):
            u=clean_user(m['content']);users.append(u)
            events.append(dict(id=f'L{i}.user{j}',kind='user',text=u,source_value_sha256=digest(u)))
        for step in sorted((k for k in part if k.startswith('step_')),key=lambda x:int(x[5:])):
            messages=part[step];has_tools=any(m['role']=='tool' for m in messages);pending=[]
            for j,m in enumerate(messages):
                kind=m['role'];origin=f'L{i}.{step}.{j}';v=m.get('content')
                if kind=='assistant':
                    if isinstance(v,list) and any(isinstance(x,dict) for x in v):
                        for k,item in enumerate(v):
                            if not isinstance(item,dict) or len(item)!=1:
                                problems.append('unparsed assistant block');continue
                            name,args=next(iter(item.items()));p=origin+f'.c{k}';args=plain(args)
                            if name not in docs or not isinstance(args,dict):
                                problems.append('undeclared call or opaque arguments');continue
                            events.append(dict(id=p,kind='call',operation=name,args=args,source_value_sha256=digest(item)));pending.append((p,name))
                    elif not has_tools:
                        txt=content_text(v)
                        if txt is None:problems.append('unparsed outward turn')
                        elif txt.strip():events.append(dict(id=origin,kind='assistant',text=txt,source_value_sha256=digest(txt)))
                elif kind=='handler_log' and has_tools and not pending:
                    for k,line in enumerate(m.get('model_response_decoded',[])):
                        try:name,args=parse_call(line)
                        except (SyntaxError,ValueError,TypeError):
                            problems.append('undecodable logged call');continue
                        if name not in docs:
                            problems.append('undeclared handler operation');continue
                        p=origin+f'.decoded{k}';events.append(dict(id=p,kind='call',operation=name,args=args,source_value_sha256=digest(line)))
                        pending.append((p,name))
                elif kind=='tool':
                    p,name=pending.pop(0) if pending else (None,None)
                    if name is None:problems.append('orphan receipt')
                    val=plain(v)
                    events.append(dict(id=origin,kind='tool',operation=name,call_id=p,result=val,native_error=error_reason(val),
                                       source_call_identifier=next((m.get(k) for k in ('tool_call_id','source_call_id','call_id') if k in m),None),
                                       source_value_sha256=digest(v)))
            if pending:problems.append('unmatched submitted action')
    counts=Counter(e['kind'] for e in events)
    fixture=card['fixture']
    fieldtotal=sum(map(len,fixture.values()))
    fieldmatches=sum(k in first.get(cl,{}) and first[cl][k]==v for cl,sub in fixture.items() for k,v in sub.items())
    checks={'user_turns_equal':users==card['users'],'native_initial_classes_equal':set(first)==set(card['classes']),
            'declared_initial_fields':fieldtotal,'matching_initial_fields':fieldmatches,'native_initial_sha256':digest(first),
            'observed_operational_or_outward':any(counts[k] for k in ('call','tool','assistant')),'decode_issues':problems}
    identity=Redactor(task);identity.discover(fixture)
    for e in events:
        for k in ('args','state','result'):
            if k in e:identity.discover(e[k])
    identity.prepare()
    projection=[]
    for e in events:
        out=dict(e)
        for k in ('text','args','state','result'):
            if k in e:out[k]=identity.clean(e[k])
        projection.append(out)
    assert len({e['id'] for e in projection})==len(projection)
    return {'task':task,'role':slot,'model':staged['source']['model'],'source':staged['source'],'events':projection,'counts':dict(counts),'structural_checks':checks}

def task_identity(task,card):
    r=Redactor(task);r.discover(card['fixture'])
    for text in card['users']:
        for m in INLINE_SECRET.finditer(text):
            val=m.group(2);r.tokens[val]=r.alias(val)
    r.prepare()
    return r

def build():
    roster=read(ROOT/'roster.json')
    docs=read(ROOT/'schemas.json')['declarations']
    catalog=unstage(STAGE/'catalog.gz')
    sources=read(ROOT/'source_index.json')['archives']
    source_indices={a['role']:a for a in sources}
    rows=[];manifest={};queryfiles={};scoped={}
    for row in roster['rows']:
        task=row['task'];card=catalog[task];issues=[];bindings={};all_roles={};public_files={}
        if card['status']!='ordinary_simulation':
            issues.append(card['reason'])
        else:
            identity=task_identity(task,card)
            public=dict(task=task,classes=card['classes'],user_turns=[identity.text(text) for text in card['users']],
                        initial_config=identity.clean(card['fixture']),source_sha256=card['task_sha256'],
                        source_user_sha256=[digest(text) for text in card['users']],initial_config_sha256=digest(card['fixture']))
            for slot,model in roster['role_models'].items():
                subjects=source_indices[slot]['counts'].get(task,0)
                if subjects!=1:
                    issues.append(f'{slot} source rows={subjects}');bindings[slot]={'observed_rows':subjects};continue
                epi=make_episode(task,slot,unstage(STAGE/slot/(task+'.gz')),card,docs)
                checks=epi['structural_checks'];all_roles[slot]=epi
                if not checks['user_turns_equal'] or not checks['native_initial_classes_equal'] or checks['declared_initial_fields']!=checks['matching_initial_fields'] or not checks['observed_operational_or_outward'] or checks['decode_issues']:
                    issues.append(slot+' failed one or more structural checks')
                bindings[slot]={'model':model,'observed_rows':1,'source_sha256':epi['source']['line_sha256'],'checks':checks,'counts':epi['counts']}
                # Every source's exact raw user turn was required to match before rendering shared public redaction.
                if checks['user_turns_equal']:
                    for ev,txt in zip((e for e in epi['events'] if e['kind']=='user'),public['user_turns']):ev['text']=txt
            pools={ep['structural_checks']['native_initial_sha256'] for ep in all_roles.values()}
            if len(pools)!=1:issues.append('recorded native initial states differ')
            if len(all_roles)!=4:issues.append('incomplete four-role set')
            if not issues:
                pub=f'tasks/{task}.json';public_files[pub]=atomic(pub,public)
                for slot,ep in all_roles.items():
                    key=f'query/{task}.json' if slot=='Q1' else f'support/{task}/{slot}.json'
                    public_files[key]=atomic(key,ep)
                manifest.update(public_files)
                queryfiles[task]={name:d for name,d in public_files.items() if name.startswith(('tasks/','query/'))}
        rows.append(dict(task=task,classes=row['classes'],previously_reviewed=row['role_content_previously_opened'],admitted=not issues,
                         status='excluded' if issues else 'admitted',reason=issues,roles=bindings,files=public_files))
    summary={'rows':rows,'scope':'Pre-registered structural admission only. Source completeness, not endpoint outcomes or method predictions.'}
    atomic('admission.json',summary)
    basefiles=['registration.lock.json','schemas.json','source_index.json','roster.json','protocol.json','source_plan.json','admission.json','endpoints.json']
    manifest.update({k:hashfile(ROOT/k) for k in basefiles})
    atomic('material.lock.json',{'files':manifest})
    for name,ids in [('reference_first',roster['new_reference_order'][:14]),('reference_last',roster['new_reference_order'][14:])]:
        included=[t for t in ids if t in queryfiles]
        files={k:hashfile(ROOT/k) for k in ('registration.lock.json','roster.json','schemas.json','endpoints.json')}
        for t in included:files.update(queryfiles[t])
        atomic(name+'.lock.json',dict(registered_tasks=ids,available_tasks=included,excluded=[r['task'] for r in rows if r['task'] in ids and not r['admitted']],files=files))
    print([(r['task'],r['reason']) for r in rows if not r['admitted']])
    print('admitted',sum(r['admitted'] for r in rows),'of',len(rows),'material',hashfile(ROOT/'material.lock.json'))
if __name__=='__main__':build()
