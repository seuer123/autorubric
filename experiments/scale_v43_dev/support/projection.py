"""Parse inert OpenHands JSON. Export event kinds, bindings and hashes, never native payloads."""
from collections import Counter
from difflib import SequenceMatcher
from hashlib import sha256
from itertools import combinations
import json
import re

UUID=re.compile(r'(?<![\w-])[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}(?![\w-])',re.I)
STAMP=re.compile(r'\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})\b')
VISIBLE={'content','code','command','browser_actions','outputs','path','start','end','new_str','old_str','file_text'}
TYPES={'browse_interactive':'browse','browse':'browse','run_ipython':'run_ipython','run':'run','read':'read','write':'write','edit':'edit'}
BOUNDARY={'message','finish','reject','agent_state_changed','change_agent_state'}
SEMANTIC_OPS={'goto','click','dblclick','fill','select_option','press','type','scroll','go_back','send_msg_to_user','hover','upload_file','open','read','read_text','write','write_text','save','listdir','read_excel','to_excel','load_workbook','read_csv','to_csv','get','post','put','patch','append','rename','copy','move','mkdir','print','display'}

def sha(b): return sha256(b).hexdigest()
def serial(v): return json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()
def fmt(v): return (json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()
def as_text(x): return x if isinstance(x,str) else serial(x).decode()

def duplicate_norm(text,aliases):
    def alias(match):
        s=match.group(0).lower()
        if s not in aliases:aliases[s]=f'<uuid:{len(aliases)}>'
        return aliases[s]
    text=UUID.sub(alias,text);text=STAMP.sub('<iso timestamp>',text)
    return ' '.join(text.split())

def line_match(lines,text):
    end=0; spans=[]
    for line in lines:
        pos=text.find(line,end)
        if pos<0:return []
        end=pos+len(line);spans.append([pos,end])
    return spans

def run_projection(role, trace, prompt, receipt):
    if not isinstance(trace,list) or not trace: raise ValueError('empty_or_unrecognized_native_array')
    lines=[s.strip() for s in prompt.splitlines() if s.strip()]
    rows=[];by_id={};aliases={};visible=[];segments=[];issues=[];anchors=[];root_user=[];observations=[]; known_tool_ids=[]
    for ix,evt in enumerate(trace):
        if not isinstance(evt,dict): raise ValueError('nonobject_event')
        event_id=evt.get('id');source=evt.get('source');a=evt.get('action');o=evt.get('observation')
        if not isinstance(event_id,int) or not (isinstance(a,str)^isinstance(o,str)): raise ValueError('unknown_native_record')
        typ='action' if a else 'observation'; kind=a or o
        if not re.fullmatch(r'[A-Za-z_]{1,50}',kind): raise ValueError('non_schema_event_kind')
        if source not in {'user','agent','environment','system',None}:source='other'
        if event_id in by_id or (rows and event_id<=rows[-1]['id']):issues.append(['nonincreasing_or_duplicate_id',event_id]);
        r={'id':event_id,'source_native':source,'type':typ,'kind':kind};payload=''; sem=[]
        if a:
            args=evt.get('args') or {}; args={k:v for k,v in args.items() if k in VISIBLE}
            if source=='user' and a=='message':
                text=args.get('content','');user_sha=sha(as_text(text).encode());r.update(user_message_sha256=user_sha,names_task_md='task.md' in as_text(text).lower());root_user.append(user_sha)
            if a not in BOUNDARY:known_tool_ids.append(event_id)
            p=as_text(args);payload=duplicate_norm(p,aliases)
            if a in TYPES:
                sem=sorted({m.group(1).lower() for m in re.finditer(r'\b([A-Za-z_][\w]*)\s*\(',p) if m.group(1).lower() in SEMANTIC_OPS})
                r['public_operation_vocabulary_matches']=sem
        else:
            raw=evt.get('content');text=as_text(raw) if raw is not None else '';extra=evt.get('extras') or {};cause=evt.get('cause');origin=by_id.get(cause);bound=bool(origin and origin['type']=='action' and TYPES.get(origin['kind'],origin['kind'])==kind)
            r.update(cause=cause if isinstance(cause,int) else None,bound_prior_compatible_action=bound,content_sha256=sha(text.encode()),content_bytes=len(text.encode()))
            if isinstance(extra.get('error'),bool):r['browser_error_flag']=extra['error']
            if isinstance(extra.get('exit_code'),int):r['shell_exit_code']=extra['exit_code']
            if not text:issues.append(['empty_observation',event_id]);
            if not bound:issues.append(['unbound_or_unrecognized_correspondence',event_id]);
            observations.append(r)
            anchors_here=line_match(lines,text) if lines else []
            if anchors_here:
                anchors.append({'id':event_id,'cause':r['cause'],'ordered_trimmed_line_spans':anchors_here,'contains_exact_prompt_bytes_as_utf8':prompt in text})
            # Remove prompt verbatim from the overlap heuristic if embedded in native renderer material.
            overlap_text=text
            for lo,hi in reversed(anchors_here):overlap_text=overlap_text[:lo]+' '+overlap_text[hi:]
            payload=duplicate_norm(text,aliases);r['nonprompt_token_source']=False if anchors_here else True
        actual_value=(typ,source,kind,payload,r.get('browser_error_flag'),r.get('shell_exit_code'));visible.append(sha(serial(actual_value)))
        # The role-level whole-view fingerprint retains event ordering and object relationships through paired causes.
        if o:visible[-1]=sha(serial([visible[-1], next((j for j,prev in enumerate(rows) if prev['id']==r['cause']),None)]))
        r['normalized_event_sha256']=visible[-1];rows.append(r);by_id[event_id]=r
        if not (source=='user' or kind in BOUNDARY or (o and anchors_here)):
            obs_text=duplicate_norm(overlap_text,{}) if o else payload
            tokens=re.findall(r'[\w]+|[^\w\s]',obs_text.lower());segments.append({'index':ix,'kind':(typ,kind,tuple(sem)), 'words':tokens[:6000],'exact':visible[-1]})
    counts=Counter(x['cause'] for x in observations if x['bound_prior_compatible_action']);unbound=[x for x in known_tool_ids if counts[x]!=1]
    if unbound:issues.extend(['tool_action_result_count_not_one',x] for x in unbound)
    meaningful_start=next((j for j,r in enumerate(rows) if anchors and r['id']==anchors[0]['id']),-1)
    post=[x for x in segments if x['index']>meaningful_start];shingles=set()
    for segment in post:
        ts=segment['words'];shingles.update(sha(serial(ts[i:i+5]))[:24] for i in range(max(0,len(ts)-4)))
    unique_shape=[x['kind'] for x in post];exact_nonprompt=[x['exact'] for x in post];event_ids=[r['id'] for r in rows]
    missing=[[l+1,h-1] for l,h in zip(event_ids,event_ids[1:]) if h>l+1]
    out={'role':role,'source':receipt,'events':rows,'visible_event_count':len(rows),'tool_action_count':len(known_tool_ids),'observation_count':len(observations),'paired_nonempty_observations':sum(bool(r['bound_prior_compatible_action'] and r['content_bytes']) for r in observations),'each_observed_tool_has_one_nonempty_receipt':bool(known_tool_ids) and not issues,'structural_issues':issues,'internal_native_id_gap_ranges':missing,'last_native_event':[rows[-1]['id'],rows[-1]['kind']],'explicit_terminal_finish':rows[-1]['kind']=='finish','public_prompt_anchors':anchors,'root_user_content_hashes':root_user,'ordered_normalized_visible_sha256':sha(serial(visible)),'post_prompt_segment_count':len(post),'post_prompt_normalized_sha256':sha(serial(exact_nonprompt)) if post else None}
    return out,{'shape':unique_shape,'shingles':shingles}

def compare(rows,sigs):
    result=[]
    for a,b in combinations(rows,2):
        x,y=sigs[a['role']],sigs[b['role']];left=x['shingles'];right=y['shingles'];total=len(left|right)
        lexical=len(left&right)/total if total else None;route=SequenceMatcher(None,x['shape'],y['shape'],autojunk=False).ratio() if x['shape'] and y['shape'] else None
        if a['ordered_normalized_visible_sha256']==b['ordered_normalized_visible_sha256']:grade='normalized_equal'
        elif a['post_prompt_normalized_sha256'] and a['post_prompt_normalized_sha256']==b['post_prompt_normalized_sha256']:grade='post_prompt_normalized_equal'
        elif lexical is None or route is None or not (a['public_prompt_anchors'] and b['public_prompt_anchors']):grade='insufficient_comparison'
        elif lexical>=.85 and route>=.8:grade='possible_lexical_route_duplicate'
        elif x['shape']!=y['shape']:grade='observably_different_routes'
        else:grade='same_route_shape_different_visible_text'
        result.append({'roles':[a['role'],b['role']],'post_prompt_tool_route_similarity':round(route,4) if route is not None else None,'post_prompt_token_shingle_jaccard':round(lexical,4) if lexical is not None else None,'result':grade})
    return result
