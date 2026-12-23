"""Project lexical, whitelisted fields for pre-approved task rows only. Staging files are private and removed on delivery."""
import gzip
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from sources import *
STAGE=ROOT/'.stage'
def json_value(d,span):
    return json.loads(d.raw[span[0]:span[1]])
def utterance(x):
    if isinstance(x,str):
        return re.sub(r'<think>.*?</think>','',x,flags=re.S) if '</think>' in x else ('' if '<think>' in x else x)
    return x

def steps(d,sp):
    out=[]
    for msg in d.array(sp):
        fields=d.fields(msg[0])
        role=d.scalar(fields['role']) if 'role'in fields else ''
        selected={'role':role}
        if role=='handler_log' and 'model_response_decoded' in fields:
            selected['model_response_decoded']=field(d,fields,'model_response_decoded')
        elif role in {'assistant','tool','state_info','user'}:
            for k in ('name','class_name','tool_call_id','call_id','source_call_id','content'):
                if k in fields:selected[k]=field(d,fields,k)
            if role=='assistant':selected['content']=utterance(selected.get('content'))
        out.append(selected)
    return out
def native(d,span):
    logs=[]
    for part in d.array(span):
        if d.raw[part[0]]==91:logs.append(steps(d,part));continue
        turns={}
        for k,p in d.fields(part[0]).items():
            if re.fullmatch(r'step_\d+',k):turns[k]=steps(d,p)
            elif k=='begin_of_turn_query':
                if d.raw[p[0]]==91:turns[k]=[m for m in steps(d,p) if m['role']=='user']
                else:
                    f=d.fields(p[0]);turns[k]=[{'role':'user','content':field(d,f,'content')}] if d.scalar(f['role'])=='user' else []
        logs.append(turns)
    return logs

def put_private(path,data):
    path.write_bytes(gzip.compress(canonical(data),mtime=0))
    path.chmod(0o600)

def one_archive(job):
    role,arc,allow=job
    raw=get(arc['url'],arc['size'],arc['blob'])
    assert len(raw)==arc['size']
    disk=STAGE/role;disk.mkdir(exist_ok=True)
    ref={'model':arc['model_mode'],'url':arc['url'],'git_blob':arc['blob'],'archive_sha256':sha(raw),'archive_bytes':len(raw)}
    counts={t:0 for t in allow};offset=0
    for line in raw.splitlines(keepends=True):
        d=Document(line);f=d.fields()
        if 'id' in f:
            tid=d.scalar(f['id'])
            if tid in counts:
                counts[tid]+=1
                if counts[tid]==1:
                    src={**ref,'offset':offset,'length':len(line),'line_sha256':sha(line)}
                    logs=native(d,f['inference_log']) if 'inference_log' in f else []
                    put_private(disk/(tid+'.gz'),{'source':src,'log':logs})
        offset+=len(line)
    return {**ref,'role':role,'counts':counts}
def main():
    reg=read(ROOT/'registration.lock.json')
    assert all(hashfile(ROOT/name)==s for name,s in reg['files'].items())
    STAGE.mkdir(mode=0o700,exist_ok=True)
    catalog,src=get_catalog();put_private(STAGE/'catalog.gz',catalog)
    allow={tid for tid,t in catalog.items() if t['status']=='ordinary_simulation'}
    roles=read(ROOT/'roster.json')['role_models']
    archives=read(ROOT/'source_plan.json')['archives']
    jobs=[(role,next(a for a in archives if a['model_mode']==model),allow) for role,model in roles.items()]
    with ThreadPoolExecutor(max_workers=4) as pool:
        index=list(pool.map(one_archive,jobs))
    dump('source_index.json',{'catalog':src,'archives':index})
    print([(r['role'],sum(r['counts'].values())) for r in index],flush=True)
if __name__=='__main__':main()
