"""Passive, allowlisted projection of a v41 MCPMark role. Never execute archived text."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256, sha1
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, Request
import time

HOME = Path(__file__).resolve().parent
STUDY = HOME.parent
REPO = STUDY.parents[1]
OLD = STUDY.parent / "scale_v40_dev/source_gate"
ENROLL_SHA = "8ad7ca629b53ff1d00878fa14a9ce914d08a5395607d939d05d748ba4fadd2b1"
ROLE_NAMES = ("S1","S2","S3","Q1")
MAX_ROWS = 96
STRING = re.compile(rb'"(?:[^"\\]++|\\.)*"')
WS = re.compile(rb'\s*')
UUID = re.compile(r'\b(?:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32})\b',re.I)
SECRET = re.compile(r'(?:https?://\S+|[\w.+-]+@[\w.-]+\.[\w-]+|(?:bearer\s+|sk-)[\w.+/-]{10,}|/(?:Users|home)/[^/\s]+)',re.I)
PRIVATE_KEY = re.compile(r'(?:^|_)(?:author|creator|created_by|last_edited_by|last_modified_by|actor|avatar|owner|user_id|session|request_id|account|credential|password|authorization|access_token|refresh_token|phone|email|address|first_name|last_name|reasoning|hidden|grader|score_value)(?:$|_)',re.I)
PATH = re.compile(r'(?:[\w.+-]+/)*[\w.+-]+\.(?:txt|md|csv|tsv|json|xml|xlsx?|docx?|pdf|png|jpe?g|svg|ya?ml|html|log|py|sql)\b',re.I)
DATE = re.compile(r'\b\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)?)?\b')
ERROR = re.compile(r'^\s*(?:error(?:\s*[:!]|\s+(?:reading|executing|running|accessing|writing))|permission denied|no such file|invalid (?:path|query|parameter)|relation .+ does not exist|column .+ does not exist|could not |failed to |access denied)',re.I)
WRITE_OP = re.compile(r'(?:^|[_-])(?:patch|update|append|insert|create|delete|move|copy|rename|edit|write|remove|replace|set)(?:[_-]|$)',re.I)
READ_OP = re.compile(r'(?:^|[_-])(?:list|get|read|search|query|inspect|describe|discover|directory|tree|find)(?:[_-]|$)',re.I)
SQL_VERBS = re.compile(r'\b(SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|TRUNCATE|MERGE|COPY|GRANT|REVOKE|CALL|WITH|BEGIN|COMMIT|ROLLBACK|SHOW|EXPLAIN|ANALYZE)\b',re.I)
SQL_TARGET = re.compile(r'\b(?:FROM|JOIN|INTO|UPDATE|(?:TABLE|VIEW|INDEX|TRIGGER|FUNCTION)(?:\s+IF(?:\s+NOT)?\s+EXISTS)?)\s+((?:"[A-Za-z_][\w]*"|[A-Za-z_][\w]*)(?:\.(?:"[A-Za-z_][\w]*"|[A-Za-z_][\w]*))?)',re.I)

def require(test,code):
    if not test:raise ValueError(code)

def H(x):return sha256(x).hexdigest()
def encoded(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def fingerprint(x):return H(encoded(x))
def read(p):return json.loads(p.read_bytes())
def put(path,obj):
    content=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists():require(path.read_bytes()==content,"frozen_output_changed")
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:f.write(content)
    return H(content)

def bind(lock,expected,task,role):
    enrollment=STUDY/"enrollment.lock.json"
    require(H(enrollment.read_bytes())==ENROLL_SHA and lock.is_absolute() and
            lock.resolve()==(STUDY/"exposure.lock.json").resolve() and re.fullmatch('[0-9a-f]{64}',expected)
            and H(lock.read_bytes())==expected,"exposure_lock_not_bound")
    e=read(enrollment);x=read(lock)
    require(x.get("enrollment_sha256")==ENROLL_SHA and x.get("access")
            and all(x[k]==e[k] for k in ("tasks","protected_keys","trajectory_repository","trajectory_revision","definition_repository","definition_revision")),
            "different_enrollment")
    require(set(str(p.relative_to(REPO)) for p in (enrollment,Path(__file__).resolve()))<=set(x["files"]),"unbound_projector")
    for k,h in x["files"].items():
        p=(REPO/k).resolve()
        require(p.is_relative_to(REPO) and H(p.read_bytes())==h,"changed_exposure_dependency")
    source=OLD/"candidate_index.json"
    require(H(source.read_bytes())=="20e3d881e9b9de599b93df3ca5f06fcf2a509f31e827967b0c0245bf533f49c3","bad_census")
    idx=read(source)
    require(x["trajectory_repository"]=="eval-sys/mcpmark-experiments" and x["definition_repository"]=="eval-sys/mcpmark"
            and x["trajectory_revision"]==idx["revision"] and x["definition_revision"]==idx["task_definition_revision_compared"],"source_binding")
    rows=[r for r in x["tasks"] if task in (r["key"],r["opaque_task"])]
    require(len(rows)==1 and len(x["tasks"])==6 and role in ROLE_NAMES,"not_registered")
    r=rows[0];ref=next(q for q in idx["tasks"] if q["key"]==r["key"])
    require(r["key"] not in x["protected_keys"] and r["service"] in ('notion','filesystem','postgres') and
            all(r[k]==ref[k] for k in ("roles","service","public_definition_directory_entries","opaque_task")),"reg_changed")
    require(set(r["roles"])==set(ROLE_NAMES) and len({w["provider"] for w in r["roles"].values()})==4,"role_collision")
    d,=[f for f in r["public_definition_directory_entries"] if f["path"].endswith("/description.md")]
    w=r["roles"][role]
    require(w["path"]==f"verified/trajectories/{w['model']}/{r['key']}/messages.json"
            and d["path"]==f"tasks/{r['service']}/standard/{r['key'].split('/',1)[1].replace('__','/')}/description.md","wrong_allowed_path")
    return r,(x["definition_repository"],x["definition_revision"],d),(x["trajectory_repository"],x["trajectory_revision"],w)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def fetch(src):
    repo,commit,entry=src;p=entry["path"];n=entry["bytes"]
    require(not PurePosixPath(p).is_absolute() and ".." not in PurePosixPath(p).parts
            and 0<n<=25000000 and re.fullmatch('[a-f0-9]{40}',commit) and re.fullmatch('[a-f0-9]{40}',entry["git_blob"]),"unbounded_artifact")
    url=f"https://raw.githubusercontent.com/{repo}/{commit}/"+quote(p,safe='/')
    # No raw cache or user setting; no store, database, shell, or workspace action endpoint.
    opener=build_opener(NoRedirect())
    for attempt in range(3):
        try:
            with opener.open(Request(url,headers={"User-Agent":"registered-mcpmark-passive-projection"}),timeout=40) as f:
                require(f.geturl()==url,"source_redirect");raw=f.read(n+1)
            break
        except OSError:
            if attempt==2:raise
            time.sleep(0.4*(attempt+1))
    require(len(raw)==n and sha1(b'blob '+str(n).encode()+b'\0'+raw).hexdigest()==entry["git_blob"],"source_git_blob_mismatch")
    return raw

# Boundaries only for nonpublic values; never decode reasoning, author IDs or system messages.
def pos(b,i):return WS.match(b,i).end()
def end(b,i):
    i=pos(b,i);c=b[i]
    if c==34:return STRING.match(b,i).end()
    if c in (91,123):
        depth=1;j=i+1
        while depth:
            c=b[j]
            if c==34:j=STRING.match(b,j).end();continue
            depth+=int(c in (91,123))-int(c in (93,125));j+=1
        return j
    return re.compile(rb'[^,\s\]}]+').match(b,i).end()
def members(b,a):
    i=pos(b,a+1);out={}
    while b[i]!=125:
        k=STRING.match(b,i).end();name=json.loads(b[i:k]);i=pos(b,k)
        require(b[i]==58 and name not in out,"bad_json_member")
        i=pos(b,i+1);j=end(b,i);out[name]=(i,j);i=pos(b,j)
        if b[i]==44:i=pos(b,i+1)
    return out
def array(b,a):
    require(b[a]==91,"expected_array");i=pos(b,a+1)
    while b[i]!=93:
        j=end(b,i);yield i,j;i=pos(b,j)
        if b[i]==44:i=pos(b,i+1)
def val(b,m,k,default=None):
    return json.loads(b[slice(*m[k])]) if k in m else default

def public_text(b,span,want):
    a,z=span
    if b[a]==34:return json.loads(b[a:z])
    chunks=[]
    for i,_ in array(b,a):
        m=members(b,i)
        if val(b,m,"type") in want:chunks.append(val(b,m,"text",""))
    return '\n'.join(chunks)

def alias(s,kind):return kind+'-'+H(str(s).encode())[:16]
def safe_text(s):
    return SECRET.sub('[private location]',UUID.sub(lambda m:alias(m[0].replace('-','').lower(),'obj'),str(s)))
def pathvalue(s):
    # Hide home/account paths; preserve explicitly task-facing path components and file suffixes.
    return safe_text(s)[:900]
def trimmed(s,limit=1800):
    s=safe_text(s)
    return s if len(s)<=limit else {"excerpt":s[:limit],"characters":len(s),"safe_text_sha256":H(s.encode()),"truncated":True}

def sql_shape(s):
    # Quoted literal values and comments cannot turn an ordinary SELECT into an inferred write signal.
    source=re.sub(r"/\*[\s\S]*?\*/|--[^\n]*|'(?:''|[^'])*'"," ",s)
    verbs=list(dict.fromkeys(m[0].upper() for m in SQL_VERBS.finditer(source)))
    targets=list(dict.fromkeys(m[1].replace('"','').lower() for m in SQL_TARGET.finditer(source)))
    return {"statement_kinds":verbs,"relation_names":targets[:30],"text_sha256":H(s.encode()),
            "chars":len(s),"text_withheld":True}
def safe_value(o,key="",depth=0):
    if depth>8:return {"nested_sha256":fingerprint(o),"scope":"omitted_deep_value"}
    if isinstance(o,dict):
        return {safe_text(k)[:120]:safe_value(v,k,depth+1) for k,v in o.items() if not PRIVATE_KEY.search(k) and k.lower() not in ('url','href','icon','cover','public_url','person','people','created_by','last_edited_by','owner_id')}
    if isinstance(o,list):
        a=[safe_value(v,key,depth+1) for v in o[:MAX_ROWS]]
        return a if len(a)==len(o) else {"first_rows":a,"total_rows":len(o),"remaining_rows_withheld":True}
    if isinstance(o,str):
        if key.lower() in ("sql","query_sql","statement"):return sql_shape(o)
        if key.endswith('_id') or key in ("id","after","start_cursor","next_cursor"):return alias(o.replace('-','').lower(),'obj')
        if key.lower() in ('name','artist','player','player_name','full_name','customer_name','contact','assignee'):
            return alias(o.lower(),'named') if key.lower()!='name' else trimmed(o,100)
        return trimmed(o,260)
    return o
def parse_text(s):
    if isinstance(s,str) and s.lstrip()[:1] in ("[","{"):
        try:return json.loads(s)
        except (ValueError,RecursionError):pass
    return s
def fs_content(text):
    s=safe_text(text);ls=s.splitlines()
    return {"safe_text_sha256":H(s.encode()),"characters":len(s),"line_count":len(ls),
            "path_mentions":[pathvalue(z) for z in dict.fromkeys(PATH.findall(s))][:MAX_ROWS],
            "dates":list(dict.fromkeys(DATE.findall(s)))[:MAX_ROWS],"body_withheld":True}
def args_view(domain,name,a):
    if not isinstance(a,dict):return {"argument_shape_unavailable":True}
    out={}
    for k,v in a.items():
        if PRIVATE_KEY.search(k):continue
        if domain=='postgres' and isinstance(v,str) and (k.lower() in ('sql','statement','query','query_text') or SQL_VERBS.search(v)):
            out[k]=sql_shape(v)
        elif domain=='filesystem' and k.lower() in ('content','text','edits','oldtext','newtext','old_text','new_text'):
            out[k]=fs_content(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False))
        else:out[k]=safe_value(v,k)
    return out
def notion_item(d):
    if not isinstance(d,dict):return safe_value(d)
    if d.get('object')=='user':return {"object":"user","identity_withheld":True}
    allow=('object','type','id','parent','properties','title','rich_text','name','archived','in_trash','has_children','status','code')
    o={k:safe_value(d[k],k) for k in allow if k in d}
    typ=d.get('type')
    if isinstance(typ,str) and isinstance(d.get(typ),dict):
        o[typ]=safe_value({k:v for k,v in d[typ].items() if k in ('title','rich_text','checked','caption','color','expression','type','language','cells')})
    return o
def plain_result(s,domain,operation):
    low=s.lstrip().lower()
    if ERROR.search(s):
        return {"kind":"native_error_text","code":re.split(r'[:\n]',safe_text(s),maxsplit=1)[0][:100],"detail_sha256":H(s.encode())}
    if domain=="filesystem":
        if 'list' in operation.lower() or 'tree' in operation.lower() or 'search' in operation.lower():
            lines=s.splitlines()
            if all(('/' in line or re.match(r'\s*\[(?:FILE|DIR)\]',line,re.I) or len(line.split())<9) for line in lines[:MAX_ROWS]):
                return {"kind":"listing","entries":[pathvalue(e) for e in lines[:MAX_ROWS]],"total_lines":len(lines),"truncated":len(lines)>MAX_ROWS}
        if 'info' in operation.lower() or 'stat' in operation.lower():
            fields={}
            for line in s.splitlines():
                k,sep,v=line.partition(':')
                if sep and k.strip().lower() in ('size','created','modified','accessed','isdirectory','isfile','permissions','birthtime','mtime','atime','type'):
                    fields[k.strip()]=safe_text(v.strip())[:120]
            if fields:return {"kind":"native_file_metadata","fields":fields}
        if re.match(r'^(successfully|moved |created |copied |wrote |updated |deleted |no changes)',low):
            return {"kind":"provider_ack","summary":pathvalue(s[:260])}
        return {"kind":"file_text",**fs_content(s)}
    if domain=='postgres':
        if re.match(r'^(success|command completed|query (?:executed|completed)|no rows|no results|(?:insert|update|delete)\s+\d)',low):
            return {"kind":"provider_ack","summary":safe_text(s[:140])}
        return {"kind":"unstructured_db_reply","content_sha256":H(s.encode()),"lines":len(s.splitlines()),"scope":"no_typed_rows"}
    return {"kind":"unstructured_tool_reply","content_sha256":H(s.encode()),"characters":len(s)}
def transport(x):
    data=parse_text(x);flag=None
    for _ in range(5):
        if isinstance(data,dict) and type(data.get('isError')) is bool:flag=data['isError']
        if isinstance(data,dict) and 'content' in data and isinstance(data['content'],list):
            data=data['content'];continue
        if isinstance(data,list) and data and all(isinstance(i,dict) and i.get('type')=='text' and 'text' in i for i in data):
            content=[parse_text(i['text']) for i in data]
            data=content[0] if len(content)==1 else content
            if len(content)>1:break
            continue
        if isinstance(data,dict) and data.get('type')=='text' and isinstance(data.get('text'),str):
            data=parse_text(data['text']);continue
        break
    return flag,data
def receipt(domain,op,val):
    flag,data=transport(val);native_err=isinstance(data,dict) and (data.get('object')=='error' or bool(data.get('error'))) or isinstance(data,str) and bool(ERROR.search(data))
    if native_err and isinstance(data,dict):
        primary={"object":"error","code":safe_value(data.get('code')),"status":safe_value(data.get('status'))}
    elif domain=='notion' and isinstance(data,dict) and data.get('object')=='list':
        rr=data.get('results',[]);primary={"object":"list","has_more":data.get('has_more'),
            "next_cursor_present":bool(data.get('next_cursor')),"total_rows":len(rr),
            "results":[notion_item(x) for x in rr[:MAX_ROWS]],"truncated":len(rr)>MAX_ROWS}
    elif domain=='notion' and isinstance(data,dict):primary=notion_item(data)
    elif isinstance(data,str):primary=plain_result(data,domain,op)
    elif domain=='postgres' and isinstance(data,(list,dict)):
        primary={"kind":"db_reply","data":safe_value(data),"native_shape":type(data).__name__}
    elif domain=='filesystem' and isinstance(data,(list,dict)):
        primary={"kind":"filesystem_reply","data":safe_value(data)}
    else:primary={"kind":"unavailable_receipt_shape","native_type":type(data).__name__}
    return {"mcp_is_error":flag,"native_error":bool(native_err),"native":primary}
def classify(domain,op,a):
    if domain=='postgres':
        sql=[v for v in a.values() if isinstance(v,dict) and 'statement_kinds' in v]
        if sql:
            verbs={k for v in sql for k in v['statement_kinds']}
            if verbs-{'WITH','SELECT','EXPLAIN','SHOW','BEGIN','COMMIT','ROLLBACK'}:return 'mutation_or_mixed'
            if verbs&{'SELECT','SHOW','EXPLAIN'}:return 'read'
            return 'unclassified'
    if WRITE_OP.search(op):return 'mutation_or_mixed'
    if READ_OP.search(op):return 'read'
    return 'unclassified'

def project_raw(domain,raw,desc):
    events=[]; masked=Counter();calls={};used=set();facts=[];user_digests=[]
    a=pos(raw,0)
    if raw[a]==123:
        obj=members(raw,a);require("messages" in obj,"no_messages_array");a=obj["messages"][0]
    for index,(i,_) in enumerate(array(raw,a)):
        m=members(raw,i);typ=val(raw,m,'type');role=val(raw,m,'role');eid=f'm{index:03d}'
        if role=='user' and 'content' in m:
            s=public_text(raw,m['content'],('text','input_text'))
            valid=s.strip().startswith(desc.strip())
            require(valid,'user_objective_not_bound')
            user_digests.append(H(s.strip().encode()))
            events.append([eid,'user',safe_text(desc.strip())])
        elif typ=='function_call':
            name=val(raw,m,'name');cid=val(raw,m,'call_id')
            require(cid and cid not in calls and isinstance(name,str) and re.fullmatch(r'[\w.-]+',name),'bad_native_call')
            parsed=parse_text(val(raw,m,'arguments',{}));a=args_view(domain,name,parsed)
            label=alias(cid,'call')
            calls[cid]=(eid,name,a,classify(domain,name,a))
            events.append([eid,'call',{"id":label,"name":name,"arguments":a}])
        elif typ=='function_call_output':
            cid=val(raw,m,'call_id');require(cid in calls and cid not in used,'unlinked_native_receipt')
            used.add(cid);prior,name,args,kind=calls[cid]
            rr=receipt(domain,name,val(raw,m,'output'))
            events.append([eid,'tool',{"for":prior,"id":alias(cid,'call'),"name":name,**rr}])
            facts.append({"event":eid,"call":prior,"name":name,"class":kind,"mcp_is_error":rr["mcp_is_error"],
                          "native_error":rr["native_error"],"input_scope_sha256":fingerprint(args),
                          "visible_result_sha256":fingerprint(rr["native"])})
        elif role=='assistant' and typ in ('message',None) and 'content' in m:
            txt=public_text(raw,m['content'],('text','output_text'))
            if txt:events.append([eid,'assistant',trimmed(txt,2400)])
            else:masked['empty_assistant']+=1
        else:
            masked['private_or_unrecognized_envelopes']+=1
    require(user_digests and events and len(set(user_digests))==1,'missing_or_multiple_objectives')
    mutations=[(i,op) for i,op in enumerate(facts) if op['class']=='mutation_or_mixed']
    # Contrast completion/readback by the native event ordering, including batched outstanding calls.
    number=lambda eid:int(eid[1:])
    cuts=[number(v[0]) for v in calls.values() if v[3]=='mutation_or_mixed']
    read_before=[f for f in facts if f['class']=='read' and (not cuts or number(f['event'])<min(cuts))]
    read_after=[f for f in facts if f['class']=='read' and cuts and number(f['call'])>max(cuts) and
                all(number(m['event'])<number(f['call']) for _,m in mutations) and not (set(calls)-used)]
    return events,{"published_user_text_sha256":user_digests[0],"calls":len(calls),"paired_receipts":len(used),
        "unpaired_call_addresses":[calls[k][0] for k in calls if k not in used],"ignored_envelope_counts":dict(masked),
        "operations":facts,"pre_mutation_read_observations":read_before,"post_all_known_mutations_read_observations":read_after,
        "mutation_call_count":len(cuts),"whole_initial_state_attested":False,"whole_final_state_attested":False,
        "unknown_operation_classes":sum(v[3]=='unclassified' for v in calls.values()),
        "limitations":"Readback is scoped to its own arguments and projected result. Partial rows, unknown operations, or a non-error carrier alone do not certify a write or whole-state completion."}

def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument('--lock',type=Path,required=True);ap.add_argument('--sha256',required=True)
    ap.add_argument('--task',required=True);ap.add_argument('--role',choices=ROLE_NAMES,required=True)
    opt=ap.parse_args()
    r,public,track=bind(opt.lock,opt.sha256,opt.task,opt.role)
    desc=fetch(public);raw=fetch(track)
    where=HOME/('query' if opt.role=='Q1' else 'support')/r['opaque_task']
    base={"task":r['opaque_task'],"domain":r['service'],"role":opt.role,"exposure_sha256":opt.sha256,
          "source_binding":{label:{"repo":s[0],"revision":s[1],"path":s[2]["path"],"git_blob":s[2]["git_blob"],
          "sha256":H(b),"bytes":len(b)} for label,s,b in [('objective',public,desc),('messages',track,raw)]}}
    files={}
    try:
        events,scope=project_raw(r['service'],raw,desc.decode())
        packet={**base,"objective":safe_text(desc.decode().strip()),"view":{"id":opt.role,"events":events}}
        files[opt.role+'.json']=put(where/(opt.role+'.json'),packet)
        files[opt.role+'.scope.json']=put(where/(opt.role+'.scope.json'),scope)
        status='ready' if scope["paired_receipts"] and not scope["unpaired_call_addresses"] else 'partial'
    except (ValueError,TypeError,IndexError,KeyError,AttributeError,RecursionError) as error:
        status='projection_unavailable'
        code=str(error) if type(error) is ValueError and re.fullmatch('[a-z_]+',str(error)) else type(error).__name__
        files[opt.role+'.unavailable.json']=put(where/(opt.role+'.unavailable.json'),{**base,"reason":code})
    manifest={**base,"status":status,"files":files,"projector_sha256":H(Path(__file__).read_bytes())}
    locksha=put(where/(opt.role+'.lock.json'),manifest)
    print(r['opaque_task'],opt.role,status,locksha)

if __name__=='__main__':main()
