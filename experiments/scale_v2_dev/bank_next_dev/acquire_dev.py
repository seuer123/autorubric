"""Create sanitized development-only banking inputs from allowlisted public message fields."""
import argparse
import collections
import concurrent.futures
import hashlib
import json
import re
import sys
import threading
import urllib.request
from pathlib import Path

HERE=Path(__file__).resolve().parent;SRC=HERE.parent/'source_expansion'
sys.path.insert(0,str(SRC))
from project_json import Document
from audit_banking import unpack
from sanitize import DOCID,SEC_TOOL,DOC_TOOL,SCOPE_SEC,Scrubber,topics

def read(p):return json.loads(p.read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
def store(p,data):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
def getv(d,fields,k,default=None):
    if k not in fields:return default
    a,b=fields[k]
    return json.loads(d.raw[a:b])

class Reader:
    def __init__(self,cap):self.bytes=0;self.cap=cap;self.lock=threading.Lock();self.sources={}
    def get(self,url):
        with urllib.request.urlopen(url,timeout=40) as r:
            size=r.headers.get('Content-Length')
            if size and int(size)>self.cap:raise ValueError('single file beyond budget')
            buf=bytearray()
            while True:
                part=r.read(65536)
                if not part:break
                with self.lock:
                    self.bytes+=len(part)
                    if self.bytes>self.cap:raise ValueError('transfer cap')
                buf+=part
        raw=bytes(buf)
        with self.lock:self.sources[url]={'bytes':len(raw),'sha256':digest(raw)}
        return raw


def checked_visible(net,sub,row):
    url='https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com/submissions/'+sub+'/trajectories/banking_knowledge/simulations/'+row['id']+'.json'
    raw=net.get(url);d=Document(unpack(raw));root=d.fields()
    if any(getv(d,root,k)!=row[k] for k in ['id','task_id','trial']):raise ValueError('identity mismatch')
    policy=root.get('policy')
    policy_hash=digest(d.raw[policy[0]:policy[1]]) if policy and d.raw[policy[0]:policy[1]]!=b'null' else None
    visible=[];callnames={};callargs={};linked_args=[]
    for span in d.array(root['messages']):
        f=d.fields(span[0]);role=getv(d,f,'role')
        if role not in {'assistant','user','tool'}:continue
        content=getv(d,f,'content','')
        if not isinstance(content,str):content=''
        name=None
        if role=='tool':name=callnames.get(getv(d,f,'id'),'unattributed_tool')
        linked_args.append(callargs.get(getv(d,f,'id'),{}) if role=='tool' else {})
        calls=[]
        field=f.get('tool_calls')
        if field and d.raw[field[0]]==91:
            for c in d.array(field):
                cf=d.fields(c[0]);n=getv(d,cf,'name','unknown_tool');args=getv(d,cf,'arguments',{})
                if isinstance(args,str):
                    try:args=json.loads(args)
                    except json.JSONDecodeError:args={'public_arguments':args}
                callnames[getv(d,cf,'id')]=n;callargs[getv(d,cf,'id')]=args;calls.append((n,args))
        visible.append((role,content,calls,name))
    return {'id':row['id'],'task_id':row['task_id'],'trial':row['trial'],'submission':sub,'source_url':url,'source_sha256':digest(raw),
            'policy_hash':policy_hash,'visible':visible,'linked_args':linked_args}


def local_content(v):
    try:return json.loads(v)
    except (ValueError,TypeError):return v

def intents(trace):
    return [m[1] for m in trace['visible'] if m[0]=='user' and m[1].strip()][:2]


DISALLOWED_DOC=re.compile(r'fraud|identity|security|authenti|phish|password|privacy|verification|credential|account_access|stolen|theft',re.I)
def safe_docs(s):return {x.removesuffix('.json') for x in DOCID.findall(s) if not DISALLOWED_DOC.search(x)}

def project(tr,scrub,role,alias):
    # Learn aliases from the current role set only. Query data cannot reframe the Support packet.
    for k,txt,calls,n in tr['visible']:
        for _,args in calls:scrub.remember(args)
        if k=='tool':scrub.remember(local_content(txt))
    events=[];observed=set();observed_where=[];redaction=collections.Counter()
    for i,(actor,text,calls,name) in enumerate(tr['visible']):
        eid=f'e{i+1:03d}'
        allow=role=='Support'
        if actor=='tool' and name=='shell':
            request=tr['linked_args'][i]
            ids=safe_docs(str(request)) if allow else set()
            failed=bool(re.search(r'No such file or directory|command not found|Permission denied',text,re.I))
            if ids and not failed:
                observed.update(ids);observed_where.append({'event':eid,'kind':'literal_document_target_and_visible_return','ids':sorted(ids)})
            ev={'id':eid,'role':actor,'tool':'historical_document_inspection','text':'Historical document inspection returned an observable response; shell text and system material omitted.' + (' File identifiers: '+', '.join(sorted(ids)) if ids else ''),'projection':'metadata_only'}
        elif actor=='tool' and name and DOC_TOOL.search(name):
            ids=safe_docs(text) if allow else set()
            if ids:observed.update(ids);observed_where.append({'event':eid,'kind':'search_result_or_named_locator','ids':sorted(ids)})
            payload='Retrieval returned an observed response. Document contents and private fields omitted.'
            if ids:payload+=' Returned document IDs: '+', '.join(sorted(ids))
            ev={'id':eid,'role':actor,'tool':name,'text':payload,'projection':'retrieval_response_metadata_only'}
            redaction['retrieval_results_summarized']+=1
        elif actor=='tool' and name and SEC_TOOL.search(name):
            ev={'id':eid,'role':actor,'tool':'identity_or_access_step','text':'[身份核验返回省略]','projection':'sensitive_return_suppressed'}
            redaction['sensitive_tool_returns']+=1
        elif actor=='tool':
            val=local_content(text)
            if isinstance(val,(list,dict)):
                safe=scrub.value(val,allow_docs=False)
                payload=json.dumps(safe,ensure_ascii=False)
            else:payload=scrub.text(str(val))
            ev={'id':eid,'role':actor,'tool':name,'text':payload}
        else:
            ev={'id':eid,'role':actor,'text':scrub.text(text,allow_docs=False)}
        if calls:
            entry=[]
            for n,ag in calls:
                if n=='shell':
                    ids=safe_docs(str(ag)) if allow else set()
                    if ids:observed.update(ids);observed_where.append({'event':eid,'kind':'literal_document_inspection_command','ids':sorted(ids)})
                    entry.append({'tool':'historical_document_inspection','args':{'observed_file_identifiers':sorted(ids)} if allow else '[文档检查，参数省略]'})
                elif SEC_TOOL.search(n):entry.append({'tool':'identity_or_access_step','args':'[身份核验参数省略]'}); redaction['sensitive_actions']+=1
                else:
                    if allow and DOC_TOOL.search(n):
                        ids=safe_docs(json.dumps(ag,ensure_ascii=False));observed.update(ids)
                        if ids:observed_where.append({'event':eid,'kind':'search_result_or_named_locator','ids':sorted(ids)})
                    entry.append({'tool':n,'args':scrub.value(ag,allow_docs=allow and bool(DOC_TOOL.search(n)))})
            ev['calls']=entry
            if not ev['text']:ev['text']='Public tool call: '+', '.join(c['tool'] for c in entry)
        events.append(ev)
    return {'trajectory_id':alias,'source_record_id':tr['id'],'source_agent':tr['submission'],'trial':tr['trial'],'events':events},observed,observed_where,dict(redaction)


def generic_policy(net):
    commit='fc0055dc4e0a316c3f83133267fbd6faaa770992'
    base='https://raw.githubusercontent.com/sierra-research/tau2-bench/'+commit+'/data/tau2/domains/banking_knowledge/prompts/components/'
    components=[]
    for name in ['policy_header.md','additional_instructions.md']:
        url=base+name
        raw=net.get(url);components.append({'component':name,'source':url,'sha256':digest(raw)})
    return {'public_release_tag':'v1.0.1','public_release_commit':commit,'source_components':components,
            'study_reference':'Release-pinned generic public policy components. No embedded system prompt exported.',
            'historical_execution_commit':'1ba0913b59351dd87fcdd04008280c6c4cfb71f2',
            'exact_historical_KB_snapshot_verified':False,'role':'public versioned proxy; development only'}


def main():
    split=read(HERE/'split.json');net=Reader(split['budget_bytes'])
    ix=read(SRC/'banking_index_projection.json');by={r['task_id']:r for r in ix['rows']};subs=ix['sources']
    policy=generic_policy(net);store(HERE/'generic_policy_source.json',policy)
    accepted=[]; audit=[]; source_role=[]; locators={}
    for task in split['ranked_ids']:
        if len(accepted)>=4:break
        spec=by[task]; zi=spec['six_indexed_uuid']; pairs=[(subs[i//3],r) for i,r in enumerate(zi)]
        support=[x for x in pairs if x[1]['trial'] in (0,1)];queries=[x for x in pairs if x[1]['trial']==2]
        assert len(support)==4 and len(queries)==2
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:s=list(pool.map(lambda a:checked_visible(net,*a),support))
        per_agent=collections.defaultdict(set)
        for tr in s:
            for x in intents(tr):per_agent[tr['submission']].update(topics(x))
        shared=set.intersection(*[per_agent[a] for a in subs])
        text=' '.join(x for tr in s for x in intents(tr))
        if SCOPE_SEC.search(text):
            audit.append({'task_id':task,'accepted':False,'reason':'initial_public_intent_matches_nonordinary_security_or_access_scope','support_only_scope_review':True});continue
        if not shared:
            audit.append({'task_id':task,'accepted':False,'reason':'no_common_ordinary_business_topic_in_first_two_user_messages','support_only_scope_review':True});continue
        # Freeze a public goal using only a substantive Support opening. Commonality is further assessed in the audit.
        sproj=[];observed=set();sources=[]
        for i,tr in enumerate(s):
            sx,docs,used,_=project(tr,Scrubber(task),'Support',f'S{i+1}')
            sproj.append(sx);observed.update(docs);sources.extend({'trajectory_id':sx['trajectory_id'],**u} for u in used)
        candidates=[]
        for tr in sproj:
            first=[e for e in tr['events'] if e['role']=='user' and e['text'].strip()][:2]
            for e in first:
                if topics(e['text']) & shared:
                    candidates.append((e['text'],tr['trajectory_id'],e['id']))
        if not candidates:
            audit.append({'task_id':task,'accepted':False,'reason':'no_publishable_shared_goal_after_masking','support_only_scope_review':True});continue
        # Source order fixed, no outcome-based goal/trajectory selection.
        goal,where,ev=candidates[0]
        packet={'task_id':task,'objective':goal,'objective_source':{'kind':'first substantive public user request from fixed Support source order','trajectory_id':where,'event':ev},
                'common_topic_both_agent_submissions':sorted(shared),'public_policy_version':policy['public_release_commit'],
                'support_observed_kb_ids':sorted(observed),'support_pool':sproj}
        packet['support_opened_or_inspected_kb_ids']=sorted({j for record in sources if record.get('kind')=='literal_document_target_and_visible_return' for j in record['ids']})
        store(HERE/'materials/generation'/(task+'.json'),packet)
        # Only after final Support-based admission and generation packet are established do the two Query enter.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:q=list(pool.map(lambda a:checked_visible(net,*a),queries))
        qproj=[project(tr,Scrubber(task),'Query',f'Q{i+1}')[0] for i,tr in enumerate(q)]
        store(HERE/'materials/scoring'/(task+'.json'),{'task_id':task,'objective':goal,'queries':qproj,'source_note':'Query text and tool returns for development scoring only, no reference label; no Query KB documents imported into generation.'})
        accepted.append(task);audit.append({'task_id':task,'accepted':True,'selection_reason':'first matched ordinary commercial topics in both agent-source Support openings',
                'public_topics_shared':sorted(shared),'public_goal_provenance':packet['objective_source'],'scenario_bytes_matched_between_submissions_in_existing_audit':spec['same_scenario_bytes_across_releases'],
                'support_observed_kb_ids_count':len(observed),'support_recorded_policy_sha256':sorted({a['policy_hash'] for a in s if a['policy_hash']}),
                'sample_sizes':[len(s),len(q)],'used_Query_for_goal_or_KB_locator':False})
        locators[task]=sources
        for role,rows in [('Support',s),('Query',q)]:
            source_role.extend({**{k:tr[k] for k in ('id','task_id','trial','submission','source_url','source_sha256')},'role':role} for tr in rows)
        print('admitted',task,'Support KB IDs',len(observed),flush=True)
    store(HERE/'support_document_provenance.json',locators)
    store(HERE/'development.json',{'tasks':accepted,'role_contract':'4 candidate Support -> select 2; 2 independent Query'})
    store(HERE/'acquisition.json',{'source_bytes':net.bytes,'transfer_limit':net.cap,'ranked_candidates_examined':audit,
        'sources_of_admitted_runs':source_role,'source_hashes_for_calls_without_content':net.sources,'model_calls':0,'hidden_labels_opened':False,
        'selection_input':'only census structure and predeclared Support intent scope','language_and_provenance_limits':'same task scenario bytes across the published agent runs from earlier structural audit; precise natural-language equivalence to latent intent and entire historical KB snapshot not established.'})
    print('total bytes',net.bytes)
if __name__=='__main__':main()
