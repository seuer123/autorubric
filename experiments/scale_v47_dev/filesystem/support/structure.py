"""No raw content export. Read public tagged MCP messages with v41's bound scanner and emit only structure."""
from collections import Counter
import hashlib,importlib.util,json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent;BASE=HERE.parent;EXP=BASE.parents[1]
PREV=EXP/'scale_v46_dev/next_reference_path';OLD=EXP/'scale_v41_dev/intake/project.py'
PRE_SEAL='abc825fd664ef341a33819bd8a5d420a9dedd3b115696cd14eada623cfccdb5f';SCANNER='cbf5ef8281857c7083fa43965b7153c40480d2c44f1ca982cd39ab5f3ae592a4'
READ={'list_directory','list_directory_with_sizes','search_files','read_text_file','read_multiple_files','read_file','read_media_file','get_file_info','directory_tree','list_allowed_directories','list_files','list_files_by_directory','get_directory_tree','get_file_metadata'}
WRITE={'write_file','create_directory','edit_file','move_file','copy_file','rename_file','create_file','delete_file','append_file','update_file'}

def digest(b):return hashlib.sha256(b).hexdigest()
def enc(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def pretty(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2)+'\n').encode()
def store(p,b):
    p.parent.mkdir(exist_ok=True,parents=True)
    if p.exists():assert p.read_bytes()==b,p
    else:p.write_bytes(b)
def scanner():
    assert digest(OLD.read_bytes())==SCANNER
    spec=importlib.util.spec_from_file_location('pinned_mcpmark_projection_scanner',OLD);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

def candidates():
    b=(PREV/'candidates.lock.json').read_bytes();assert digest(b)==PRE_SEAL;c=(PREV/'candidates.json').read_bytes();assert digest(c)==json.loads(b)['files']['candidates.json'];return json.loads(c)

def classify(name):
    base=re.sub(r'^(?:(?:functions|tools)[.]|(?:mcp__)?filesystem__|filesystem[._-])','',name,flags=re.I).lower()
    if base in READ:return base,'read'
    if base in WRITE:return base,'possible_write'
    return 'other_native_operation','unclassified'

def project(raw,prompt,m):
    tree=m.pos(raw,0)
    if raw[tree]==123:tree=m.members(raw,tree)['messages'][0]
    binding={};seen={};receipts={};hidden=0;messages=0;users=[];ordered=[];operation_order=[];opcounts=Counter();anomalies=[];write_ord=[];reads=[];native_last=None
    for ix,(a,b) in enumerate(m.array(raw,tree)):
        members=m.members(raw,a);typ=m.val(raw,members,'type');role=m.val(raw,members,'role');ident=f'm{ix:03}';messages+=1
        if role=='user' and 'content' in members:
            txt=m.public_text(raw,members['content'],('text','input_text'));users.append({'event':ident,'public_prompt_exact_prefix':txt.strip().startswith(prompt.strip()),'wrapped_public_prompt_sha256':digest(txt.strip().encode())});native_last='user';continue
        if typ=='function_call':
            cid=m.val(raw,members,'call_id');name=m.val(raw,members,'name');assert isinstance(name,str) and isinstance(cid,str) and cid
            if cid in seen:anomalies.append({'event':ident,'reason':'repeated_call_identifier'});continue
            opname,kind=classify(name);arg=m.parse_text(m.val(raw,members,'arguments',{}));ordinal=len(seen);seen[cid]=(ident,opname,kind,ordinal,ix);opcounts[opname]+=1;operation_order.append(opname);native_last='call'
            if kind=='possible_write':write_ord.append(ix)
            binding[ident]={'type':'call','operation':opname,'category':kind};ordered.append(['call',ordinal,name,digest(enc(arg))]);continue
        if typ=='function_call_output':
            cid=m.val(raw,members,'call_id');val=m.val(raw,members,'output');flag,returned=m.transport(val)
            if cid not in seen or cid in receipts:
                anomalies.append({'event':ident,'reason':'unlinked_or_duplicate_receipt'});continue
            origin,opname,kind,ordinal,index=seen[cid];receipts[cid]=ix;native_last='tool'
            error=flag is True or (isinstance(returned,str) and bool(m.ERROR.search(returned))) or (isinstance(returned,dict) and (returned.get('object')=='error' or bool(returned.get('error'))));nonempty=returned is not None and returned!='' and returned!=[] and returned!={}
            binding[ident]={'type':'receipt','for':origin,'operation':opname,'category':kind,'mcp_error_flag':flag,'native_error':bool(error),'nonempty_observation':nonempty}
            # Canonical digest contributes only to a complete-trajectory fingerprint; no per-person, path or file hashes are exported.
            ordered.append(['receipt',ordinal,opname,flag,digest(enc(returned))]);
            if kind=='read':reads.append((index,ix,ident))
            continue
        if role=='assistant' and typ in ('message',None) and 'content' in members:
            txt=m.public_text(raw,members['content'],('text','output_text'))
            if txt:native_last='assistant';binding[ident]={'type':'public_assistant_message','length_utf8':len(txt.encode())}
            else:hidden+=1
            continue
        hidden+=1
    missing=[v[0] for k,v in seen.items() if k not in receipts];encoded_events=enc(ordered)
    first=min(write_ord) if write_ord else None;last=max((receipts[cid] for cid,v in seen.items() if v[2]=='possible_write' and cid in receipts),default=None)
    quality={'public_prompt_present':bool(users),'public_prompt_prefix_match':bool(users) and all(v['public_prompt_exact_prefix'] for v in users),'public_prompt_addresses':[u['event'] for u in users], 'wrapped_prompt_digests':[u['wrapped_public_prompt_sha256'] for u in users], 'published_message_envelopes':messages,'ignored_envelopes':hidden,'native_calls':len(seen),'linked_native_receipts':len(receipts),'nonempty_linked_receipts':sum(v.get('nonempty_observation',False) for v in binding.values()),'error_receipts':sum(v.get('native_error',False) for v in binding.values()),'unpaired_call_addresses':missing,'binding_anomalies':anomalies,'all_observed_calls_have_one_receipt':bool(seen) and not (missing or anomalies),'operation_counts':dict(opcounts),'native_public_terminal_type':native_last,'last_public_assistant_present':native_last=='assistant','ordered_native_operation_sha256':digest(enc(operation_order)), 'ordered_data_bearing_execution_sha256':digest(encoded_events),'public_task_first_read_verified':bool(users and users[0]['public_prompt_exact_prefix']), 'native_read_receipts_before_first_write':[e for _,ri,e in reads if first is None or ri<first], 'native_read_receipts_after_all_acknowledged_writes':[e for ci,ri,e in reads if write_ord and last is not None and not missing and ci>max(write_ord) and ci>last]}
    return binding,quality
