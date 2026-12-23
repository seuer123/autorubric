"""Outcome-blind official index and sampled object audit; downloaded bytes are never executed."""
import argparse
import collections
import concurrent.futures
import gzip
import hashlib
import io
import json
import re
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

from project_json import Document

BASE=Path(__file__).resolve().parent
P=json.loads((BASE/'banking_protocol.json').read_text())
ORIGIN='https://sierra-tau-bench-public.s3.us-west-2.amazonaws.com'
PREFIX='https://raw.githubusercontent.com/sierra-research/tau2-bench/'+P['index_revision']+'/web/leaderboard/public/submissions/'
BUDGET=P['limits']['total_download_max_bytes'];CAP=P['limits']['per_object_max_bytes']
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(name,obj):(BASE/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')
def unpack(raw):
    if raw[:2]!=b'\x1f\x8b':return raw
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:body=f.read(CAP+1)
    if len(body)>CAP:raise ValueError('decoded size cap exceeded')
    return body

class Reader:
    def __init__(self,cache):
        self.cache=cache;self.total=0;self.lock=threading.Lock();self.sources={}
    def get(self,url,cache_name=None):
        raw=None
        if self.cache and cache_name and (self.cache/cache_name).is_file():raw=(self.cache/cache_name).read_bytes()
        if raw is None:
            with urllib.request.urlopen(url,timeout=50) as r:
                length=int(r.headers.get('content-length',0));assert length<=CAP
                raw=r.read(CAP+1)
        if len(raw)>CAP:raise ValueError('single-file cap')
        with self.lock:
            self.total+=len(raw)
            if self.total>BUDGET:raise ValueError('audit exceeds total byte budget')
            self.sources[url]={'bytes':len(raw),'sha256':sha(raw)}
        return raw

def simple(doc,fields,name):
    return doc.scalar(fields[name]) if name in fields else None

def list_objects(net,sub):
    prefix='submissions/'+sub+'/trajectories/'+P['domain']+'/simulations/'
    url=ORIGIN+'/?list-type=2&max-keys=1000&prefix='+urllib.parse.quote(prefix,safe='/')
    xml=ET.fromstring(net.get(url))
    assert xml.findtext('{*}IsTruncated')=='false'
    objects={}
    for e in xml.findall('{*}Contents'):
        path=e.findtext('{*}Key'); name=path.removeprefix(prefix)
        if not re.fullmatch(r'[0-9a-f-]{36}\.json',name):continue
        objects[name[:-5]]=(path,int(e.findtext('{*}Size')))
    return objects

def metadata(net,sub):
    url=PREFIX+sub+'/submission.json'
    d=Document(net.get(url));top=d.fields();m=d.fields(top['methodology'][0]);f=d.fields(top['trajectory_files'][0])
    name=simple(d,f,P['domain'])
    prefix=ORIGIN+'/submissions/'+sub+'/trajectories/'
    raw=net.get(prefix+P['domain']+'/results.json',sub+'.index')
    doc=Document(unpack(raw));topi=doc.fields();ii=doc.fields(topi['info'][0])
    model=doc.fields(ii['agent_info'][0]);user=doc.fields(ii['user_info'][0]);env=doc.fields(ii['environment_info'][0])
    profile={'submission':sub,'published_agent':simple(d,top,'model_name'),'submission_date':simple(d,top,'submission_date'),
             'release_version':simple(d,m,'tau2_bench_version'),'declared_user_simulator':simple(d,m,'user_simulator'),
             'source_commit':simple(doc,ii,'git_commit'),'trials':simple(doc,ii,'num_trials'),'seed':simple(doc,ii,'seed'),
             'agent':simple(doc,model,'llm'),'user_simulator':simple(doc,user,'llm'),'domain':simple(doc,env,'domain_name'),
             'explicit_language':simple(doc,ii,'language'),'aggregate_locator_not_fetched':prefix+urllib.parse.quote(name),
             'index_source':prefix+P['domain']+'/results.json'}
    objects=list_objects(net,sub)
    scenario={};index={};records=[]
    for span in doc.array(topi['tasks']):
        f=doc.fields(span[0]);tid=simple(doc,f,'id')
        assert tid not in scenario
        v=f['user_scenario']
        # Paired byte equality across submissions only. No string decode, no released scenario hash or scenario content.
        scenario[tid]=sha(doc.raw[v[0]:v[1]])
    for span in doc.array(topi['simulation_index']):
        f=doc.fields(span[0]);row={k:simple(doc,f,k) for k in ['id','task_id','trial','termination_reason']}
        key=(row['task_id'],row['trial'])
        if key in index:raise ValueError('duplicate task/trial index')
        loc=objects.get(row['id']); row['listed_object']=bool(loc)
        if loc:row.update(object_source=ORIGIN+'/'+loc[0],object_bytes=loc[1])
        index[key]=row;records.append(row)
    profile['task_ids']=len(scenario);profile['trial_index_entries']=len(index);profile['listed_simulation_objects']=len(objects)
    profile['termination_counts']=dict(collections.Counter(x['termination_reason'] for x in records))
    return profile,scenario,index

def record(net,sub,i):
    raw=net.get(i['object_source'],i['id']+'.bin');assert len(raw)==i['object_bytes']
    d=Document(unpack(raw));root=d.fields()
    for k in ['id','task_id','trial','termination_reason']:
        if simple(d,root,k)!=i[k]:raise ValueError('index/object identity or terminal mismatch')
    salts=hashlib.sha256();roles=collections.Counter();calls=0;visible=0;structured_content=0
    def put(x):
        salts.update(len(x).to_bytes(8,'big'));salts.update(x)
    for span in d.array(root['messages']):
        f=d.fields(span[0]);role=simple(d,f,'role')
        if role not in {'user','assistant','tool'}: continue
        parts=[]
        val=f.get('content')
        if val:
            tag=d.raw[val[0]]
            if tag==34:parts.append(d.raw[val[0]:val[1]]) # Hash public text without decoding or showing it.
            elif tag in [123,91]:structured_content+=1
        c=f.get('tool_calls')
        if c and d.raw[c[0]]==91:
            for s in d.array(c):
                fields=d.fields(s[0]);calls+=1
                for k in ['name','arguments']:
                    if k in fields:
                        a,b=fields[k];parts.append(d.raw[a:b])
        roles[role]+=1
        if parts:
            put(role.encode())
            for v in parts:put(v)
            visible+=1
    return {'record_id':i['id'],'task_id':i['task_id'],'trial':i['trial'],'role':'Support' if i['trial'] in (0,1) else 'Query',
            'submission':sub,'source':i['object_source'],'native_bytes':len(raw),'native_sha256':sha(raw),
            'visible_sequence_sha256':salts.hexdigest(),'visible_message_counts':dict(roles),
            'messages_with_projectable_visible_fields':visible,'skipped_structured_content_fields':structured_content,
            'tool_call_count':calls,'terminal':i['termination_reason'],'seed_metadata':simple(d,root,'seed'),'mode_metadata':simple(d,root,'mode'),
            'criterion':'Matched index task/run/trial/terminal; at least one assistant, one user, one tool observation, one call and nonempty allowed-field fingerprint.'}

def run(cache):
    net=Reader(cache);subs=P['submissions']
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:m=list(ex.map(lambda s:metadata(net,s),subs))
    data=[x[0] for x in m]
    for field in ['submission_date','release_version','source_commit','user_simulator','declared_user_simulator','trials','domain','seed']:
        assert len({j[field] for j in data})==1,field
    assert len({j['agent'] for j in data})==2 and data[0]['domain']==P['domain']
    common=sorted(set(m[0][1])&set(m[1][1])); ids=[]
    for t in common:
        ix=[item[2] for item in m]
        rows=[idx.get((t,n)) for idx in ix for n in range(3)]
        same=m[0][1][t]==m[1][1][t]
        ok=same and all(r and r['listed_object'] for r in rows) and len({r['id'] for r in rows})==6
        ids.append({'task_id':t,'same_scenario_bytes_across_releases':same,'indexed_4S_2Q':ok,
                    'both_have_four_distinct_indexed_trials':all(all((t,n) in i for n in range(4)) for i in ix),
                    'six_indexed_uuid':[{k:r[k] for k in ['task_id','id','trial','termination_reason','listed_object']} for r in rows if r],
                    'scope_status':'ordinary-banking scenario, policy family, write applicability and reference quality pending blind review; no task text read'})
    eligible=[r['task_id'] for r in ids if r['indexed_4S_2Q']]
    draw=sorted(eligible,key=lambda x:sha((P['seed']+'|'+x).encode()))[:2]
    jobs=[(s,mm[2][t,n]) for t in draw for s,mm in zip(subs,m) for n in range(3)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:out=list(ex.map(lambda x:record(net,*x),jobs))
    checks={}
    for t in draw:
        a=[r for r in out if r['task_id']==t]
        checks[t]={'simulations':len(a),'distinct_uuid':len({r['record_id'] for r in a}),
                  'distinct_raw_hashes':len({r['native_sha256'] for r in a}),'distinct_visible_behavior_fingerprints':len({r['visible_sequence_sha256'] for r in a}),
                  'support':sum(r['role']=='Support' for r in a),'query':sum(r['role']=='Query' for r in a),
                  'all_have_observable_interaction':all(r['visible_message_counts'].get('assistant',0)>0 and r['visible_message_counts'].get('user',0)>0 and r['visible_message_counts'].get('tool',0)>0 and r['tool_call_count']>0 for r in a),
                  'terminal_counts':dict(collections.Counter(r['terminal'] for r in a))}
    assert len(out)<=12 and len(draw)==2
    result={'domain':P['domain'],'metadata_profiles':data,'same_shared_scenario_without_decoding':sum(r['same_scenario_bytes_across_releases'] for r in ids),
            'unique_common_task_ids':len(common),'metadata_4S_2Q_eligible':len(eligible),'actual_sampled_ids':draw,'actual_sampled_records':len(out),'sample_identity_checks':checks,
            'metadata_only_eligible_remaining':len(eligible)-len(draw),'research_readiness_accepted':0,
            'language':'No explicit per-index language tag observed unless separately shown. The same non-multilingual release, matching simulator, and byte-identical same-task user-scenario fields support comparable inputs. No claim of independently verified spoken language; no language variants counted separately.',
            'family_novelty':'Banking domain is additional to earlier airline/retail; 97 task IDs must not be treated as 97 unique policy families. No cross-source family classification or formal admission.',
            'user_label_condition':'Both agents are public submissions by Sierra, produced by two model providers. The same GPT-5.2 user simulator and same source commit/seed are shared; trials are separate objects, not proof of stochastic independence.',
            'transfer_limit':'Banking knowledge may be predominantly retrieval. The sampled event structures do not establish the presence of covered writes, deceptive claims, reliable reference labels, or task-specific non-security scope. No powered formal candidate count follows from this audit.',
            'resources':{'bytes_read_including_reused_temp_inputs':net.total,'largest_read':max(s['bytes'] for s in net.sources.values()),'aggregate_monoliths_downloaded':0,'number_simulation_objects':len(out),'model_calls':0,'paid_model_api_cost_USD':0},
            'protocol_sha256':sha((BASE/'banking_protocol.json').read_bytes())}
    dump('banking_index_projection.json',{'sources':subs,'rows':ids})
    dump('banking_sample_projection.json',{'selected':draw,'rows':out})
    dump('banking_sources.json',net.sources);dump('banking_audit.json',result)
    print({k:result[k] for k in ['unique_common_task_ids','metadata_4S_2Q_eligible','actual_sampled_ids','sample_identity_checks','resources']})

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--cache',type=Path,help='Optional temporary files; script writes only sanitized projections under its own directory.')
    run(parser.parse_args().cache)
