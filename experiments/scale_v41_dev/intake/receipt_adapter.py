"""Supplement v41 immutable projections with a passive, bounded published-receipt decoder."""
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import project as p

HERE=Path(__file__).resolve().parent
EXPOSURE='1e5b4f6b112e2fbd304b4e0ec248aaf7d89721feea887e8829ef93817af9d3fd'
ORIGINAL='cbf5ef8281857c7083fa43965b7153c40480d2c44f1ca982cd39ab5f3ae592a4'
V2=HERE/'supplement'
SCOPE="Allowlisted supplemental observational fields only. Runtime handles are not fixture proofs. Postgres text is parsed as data; no SQL, Python expression, filesystem or other archived operation is executed."
TIMEPATH=re.compile(r'(?:\[private location\]|/home/[^\s/]+|/Users/[^\s/]+)/mcpmark/\.mcpmark_backups/backup_filesystem_[A-Za-z0-9_-]+')
PERSONAL=re.compile(r'(?:^|_)(?:customer|person|player|student|contact|first_name|last_name|employee|owner|representative|address|email|phone|author|login|session|birth)(?:$|_)',re.I)
DEF=re.compile(r'\b(?:create|alter|drop|grant|revoke|select|insert|update|delete|execute|nextval)\s*(?:[ (]|$)',re.I)
def normalized(s):return TIMEPATH.sub('[fixture-root]',p.safe_text(s))
def sanitize_tree(obj):
    if isinstance(obj,dict):return {k:sanitize_tree(v) for k,v in obj.items()}
    if isinstance(obj,list):return [sanitize_tree(v) for v in obj]
    if isinstance(obj,str):return normalized(obj)
    return obj

def datum(node,depth=0):
    if depth>16:raise ValueError("depth")
    if isinstance(node,ast.Constant) and type(node.value) in (str,int,float,bool,type(None)):return node.value
    if isinstance(node,(ast.Tuple,ast.List)):return [datum(c,depth+1) for c in node.elts]
    if isinstance(node,ast.Dict):
        keys=[datum(k,depth+1) for k in node.keys]
        p.require(all(isinstance(k,str) for k in keys) and len(set(keys))==len(keys),"keys")
        return dict(zip(keys,(datum(c,depth+1) for c in node.values),strict=True))
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
        v=datum(node.operand,depth+1);p.require(type(v) in (int,float),"number")
        return -v if isinstance(node.op,ast.USub) else v
    if isinstance(node,ast.Call) and not node.keywords:
        name=node.func.id if isinstance(node.func,ast.Name) else (
            node.func.attr if isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='datetime' else '')
        args=[datum(c,depth+1) for c in node.args]
        if name=='Decimal' and len(args)==1 and isinstance(args[0],str) and re.fullmatch(r'[+-]?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?',args[0]):
            return {'decimal':args[0]}
        if name in ('date','datetime','time') and 1<=len(args)<=7 and all(type(c) is int for c in args):
            return {'datetime_type':name,'parts':args}
    raise ValueError('unsupported_literal')

def db_fields(obj):
    if isinstance(obj,list):
        rows=[db_fields(x) for x in obj[:p.MAX_ROWS]]
        return rows if len(rows)==len(obj) else {'first_rows':rows,'total_rows':len(obj),'truncated':True}
    if isinstance(obj,dict):
        out={}
        for k,v in obj.items():
            if p.PRIVATE_KEY.search(k) or PERSONAL.search(k):continue
            if not re.fullmatch('[A-Za-z_][A-Za-z0-9_ .-]{0,100}',k):
                key=p.alias(k,'field')
            else:key=k
            if isinstance(v,str) and (DEF.search(v) or k.lower() in ('definition','check_clause','function_definition','source','query','expression')):
                out[key]={'definition_sha256':p.H(v.encode()),'chars':len(v)}
            else:out[key]=db_fields(v)
        return out
    if isinstance(obj,str):return p.trimmed(obj,220)
    return obj

def pg(text):
    if not isinstance(text,str):return None
    src=text.strip()
    if src.lower() in ('no results','no results found','no rows','no rows returned'):
        return {'kind':'provider_no_results','rows_returned':0,'write_effect_attested':False}
    if not src.startswith(('[','{')) or len(src)>2_000_000:return None
    try:
        tree=ast.parse(src,mode='eval')
        if sum(1 for _ in ast.walk(tree))>150000:return None
        parsed=datum(tree.body)
    except (SyntaxError,TypeError,ValueError,RecursionError):return None
    return {'kind':'typed_db_reply','row_count':len(parsed) if isinstance(parsed,list) else None,
            'whole_unambiguous_parse':True,'data':db_fields(parsed)}

def fs_sections(text,args):
    if not isinstance(text,str) or not isinstance(args,dict):return None
    names=args.get('paths',[])
    if not names or not all(isinstance(n,str) for n in names) or len(set(names))!=len(names):return None
    pieces=text.split('\n---\n')
    if len(pieces)!=len(names):return None
    rows=[]
    for fname,part in zip(names,pieces,strict=True):
        start=fname+':\n'
        if not part.startswith(start):return None
        body=part[len(start):]
        rows.append({'path':normalized(fname),'returned_text_sha256':p.H(body.encode()),
                     'returned_text_without_outer_newlines_sha256':p.H(body.strip('\r\n').encode()),
                     'characters':len(body),'line_count':len(body.splitlines())})
    return {'kind':'multiple_returned_texts','row_count':len(rows),'exact_header_order':True,
            'scope':'Hashes cover returned text segments, not an independent digest of on-disk bytes. Separator padding may vary; the second hash omits outer line breaks only.',
            'files':rows}
def narrow_raw(raw):
    a=p.pos(raw,0)
    if raw[a]==123:a=p.members(raw,a)['messages'][0]
    pairs={};items=[]
    for n,(i,_) in enumerate(p.array(raw,a)):
        members=p.members(raw,i);typ=p.val(raw,members,'type')
        if typ=='function_call':
            cid=p.val(raw,members,'call_id');pairs[cid]=(f'm{n:03}',p.val(raw,members,'name'),p.parse_text(p.val(raw,members,'arguments',{})))
        elif typ=='function_call_output':
            cid=p.val(raw,members,'call_id');ev,op,args=pairs[cid]
            items.append((f'm{n:03}',ev,op,args,p.transport(p.val(raw,members,'output'))[1]))
    return items
def role(run):
    task,which=run;reg=p.STUDY/'exposure.lock.json'
    r,_,track=p.bind(reg,EXPOSURE,task,which)
    sub=('query' if which=='Q1' else 'support')+'/'+r['opaque_task']
    base=HERE/sub;orig=base/(which+'.lock.json');ol=p.read(orig)
    packet=p.read(base/(which+'.json'));ps=p.read(base/(which+'.scope.json'))
    p.require(ol['projector_sha256']==ORIGINAL and p.H((base/(which+'.json')).read_bytes())==ol['files'][which+'.json'],"original")
    by={x[0]:x[2] for x in packet['view']['events'] if x[1]=='tool'}
    if r['service'] in ('filesystem','postgres'):
        raw=p.fetch(track)
        p.require(p.H(raw)==ol['source_binding']['messages']['sha256'],'source')
        for ev,call,op,args,body in narrow_raw(raw):
            p.require(by[ev]['for']==call and by[ev]['name']==op,'mismatched_original_address')
            extra=pg(body) if r['service']=='postgres' else fs_sections(body,args) if op=='read_multiple_files' else None
            if extra:by[ev]['native_receipt_supplement']=extra
    for op in ps['operations']:
        if r['service']=='notion' and op['name']=='API-post-page':op['class']='mutation_or_mixed'
        if r['service']=='notion' and op['name'].startswith('API-retrieve-'):op['class']='read'
        ev=by[op['event']]
        if ev.get('native_receipt_supplement'):
            op['supplement_sha256']=p.fingerprint(ev['native_receipt_supplement'])
    num=lambda e:int(e[1:]);ops=ps['operations'];mut=[op for op in ops if op['class']=='mutation_or_mixed']
    ps['pre_mutation_read_observations']=[op for op in ops if op['class']=='read' and (not mut or num(op['event'])<min(num(m['call']) for m in mut))]
    ps['post_all_known_mutations_read_observations']=[op for op in ops if op['class']=='read' and mut and
             num(op['call'])>max(num(m['event']) for m in mut) and not ps['unpaired_call_addresses']]
    ps['mutation_call_count']=len(mut);ps['unknown_operation_classes']=sum(x['class']=='unclassified' for x in ops)
    if r['service']=='filesystem':
        for ev in packet['view']['events']:ev[2]=sanitize_tree(ev[2])
    out=V2/sub;files={}
    for end,obj in (('.json',packet),('.scope.json',ps)):
        files[which+end]=p.put(out/(which+end),obj)
    kinds=dict(Counter(z['native_receipt_supplement']['kind']for z in by.values() if 'native_receipt_supplement'in z))
    stamp=p.put(out/(which+'.lock.json'),{'files':files,'original_per_role_lock_sha256':p.H(orig.read_bytes()),'status':ol['status'],
        'exposure_sha256':EXPOSURE,'adapter_sha256':p.H(Path(__file__).read_bytes()),'facts_added_by_kind':kinds,'scope':SCOPE})
    print(task,which,stamp,flush=True)
if __name__=='__main__':
    p.require(p.H((HERE/'project.py').read_bytes())==ORIGINAL,'original_compiler')
    roles=sys.argv[1:];p.require(roles and set(roles)<=set(p.ROLE_NAMES),'invalid_role')
    rows=p.read(p.STUDY/'enrollment.lock.json')['tasks']
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(role,[(r['opaque_task'],w) for r in rows for w in roles]))
