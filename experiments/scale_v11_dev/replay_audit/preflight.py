"""Derive all expected requests and eligible archived receipts without using results of the current replay."""
from pathlib import Path
from collections import Counter,defaultdict
import ast,hashlib,json
OUT=Path(__file__).resolve().parent;EXP=OUT.parents[1];REPO=EXP.parent
ORIG=EXP/'formal_v1/tool/study';MAT=ORIG.parent/'materials';REF=ORIG.parent/'reference/study'
OLD_SCOPE=EXP/'scale_v10_dev/scope_crossover';OLD_POOL=EXP/'scale_v10_dev/pool_comparison';NEW=OUT.parent/'aligned_replay'
ARMS=('random','coverage','route_direct','route_evidence')
def read(p):return json.loads(p.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def h(p):return sha(p.read_bytes())
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def key(x):return sha(dump(x).encode())
def wire(p):return (p['instruction']+'\n<protocol_data>\n'+dump({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>').encode()
def save(name,x):
    f=OUT/name;b=(json.dumps(x,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    if f.exists():assert b==f.read_bytes(),name
    else:f.write_bytes(b)
def verify(p,base):
    for n,d in read(p)['files'].items():
        f=(base/n).resolve();assert f.is_relative_to(base) and h(f)==d,n
    return h(p)
def suffix():
    for n in ast.parse((OLD_SCOPE/'run.py').read_bytes()).body:
        if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='SUFFIX':return ast.literal_eval(n.value)
    raise ValueError
def aligned(p,s):
    return {**p,'input':{**p['input'],'endpoints':{**p['input']['endpoints'],'R':p['input']['endpoints']['R']+s}}}
def recnew(q):
    l={};rows=[]
    for n,e in enumerate(q['events'],1):
        i=f'v{n:03}';payload={k:v for k,v in e.items() if k not in ('id','role')}
        l[i]=e['id'];rows.append([i,e['role'],payload['text'] if set(payload)=={'text'} else dump(payload)])
    assert len(l)==len(set(l.values()))
    return {'id':'current','events':rows},l

def run():
    roster=read(MAT/'role_index.json')['tasks'];gi=read(ORIG/'gen_index.json');gs=read(ORIG/'generation_status.json')['rows'];si=read(ORIG/'score_index.json')
    assert len(roster)==47 and len(si)==376 and len(gs)==188
    indexes={(r['task'],r['query'],r['arm']):r for r in si};gstatus={(r['task'],r['arm']):r for r in gs}
    assert len(indexes)==376 and len(gstatus)==188
    scope_source={r['conditions']['aligned_R'] for r in read(OLD_SCOPE/'score_index.json') if r['conditions']['aligned_R']}
    pool_source={r['score_id'] for r in read(OLD_POOL/'score_index.json') if r['score_id']}
    existing={'scope':scope_source,'pool':pool_source};eligible={k:{i for i in ids if (p/'score_outputs'/(i+'.json')).exists()} for (k,ids),p in zip(existing.items(),(OLD_SCOPE,OLD_POOL))}
    hist={k:read(p/'predictions.lock.json')['files'] for k,p in [('scope',OLD_SCOPE),('pool',OLD_POOL)]}
    plans=[];oldids=set();ids=set();usage=defaultdict(set);missing=Counter();arms=defaultdict(Counter);sum_pf=Counter();sources={}
    s=suffix()
    for r in roster:
        t=r['task_alias'];gen=read(MAT/r['generation']['path']);spec={k:gen[k] for k in ('objective','policy','endpoints')};assert set(gi[t])==set(ARMS)
        for q in r['reference']:
            qid=q['blind_query_alias'];pf=MAT/q['path'];assert h(pf)==q['sha256']
            qmat=read(pf);qt,lookup=recnew(qmat['query'])
            assert qmat['policy']==spec['policy'] and qmat['endpoints']==spec['endpoints']
            for a in ARMS:
                z=indexes[t,qid,a];st=gstatus[t,a];assert z['event_lookup']==lookup and z['gen_id']==st['gen_id']==gi[t][a]
                rec={'task':t,'source_task':r['source_task'],'family':r['family'],'query':qid,'arm':a,'source_gen_id':z['gen_id'],'original_score_id':z['score_id'],'missing_reason':z['generation_missing_reason'],'original_raw_packet_sha256':None,'aligned_hash':None,'wire_bytes':None,'sources_with_exact_eligible_receipt':[]}
                if not z['score_id']:
                    assert st['status']=='missing' and st['missing_reason']==rec['missing_reason'];missing[rec['missing_reason']]+=1
                else:
                    f=ORIG/'score_inputs'/(z['score_id']+'.json');p=read(f);assert key(p)==z['score_id'] and list(p)==['instruction','input','rubric','queries']
                    assert p['input']==spec and p['queries']==[qt] and st['status']=='ok' and not rec['missing_reason']
                    g=read(ORIG/'gen_outputs'/(z['gen_id']+'.json'));assert g['output']['criteria']==p['rubric']
                    aligned_p=aligned(p,s);i=key(aligned_p);n=len(wire(aligned_p))
                    assert key(p)!=i and len(wire(p))+len(s.encode())==n
                    rec.update(original_raw_packet_sha256=h(f),aligned_hash=i,wire_bytes=n)
                    rec['sources_with_exact_eligible_receipt']=sorted(k for k in eligible if i in eligible[k])
                    for k,folder in [('scope',OLD_SCOPE),('pool',OLD_POOL)]:
                        if k not in rec['sources_with_exact_eligible_receipt']:continue
                        ip=folder/'score_inputs'/(i+'.json');op=folder/'score_outputs'/(i+'.json')
                        assert dump(read(ip))==dump(aligned_p)
                        assert hist[k][str(op.relative_to(REPO))]==h(op)
                        usage[k].add(i);sources[i]=k
                    oldids.add(z['score_id']);ids.add(i);sum_pf['oversize']+=n>160000
                    arms[a]['available_logical']+=1
                    if rec['sources_with_exact_eligible_receipt']:arms[a]['potential_reused_logical']+=1
                arms[a]['planned_scoring_positions']+=1;plans.append(rec)
    data={'inputs':plans,'model':'gpt-6.2-astra','frozen_R_suffix':s,'counts':{'tasks':len(roster),'families':len({r['family'] for r in roster}),'queries':94,'planned_rubric_positions':len(gs),'rubric_statuses':dict(Counter(r['status'] for r in gs)),'original_missing_rubric_reasons_by_Q_position':dict(missing),'planned_score_positions':len(si),'planned_endpoint_cells':len(si)*2,'available_score_positions':sum(bool(r['aligned_hash']) for r in plans),'old_unique_inputs':len(oldids),'aligned_unique_inputs':len(ids),'original_to_new_hash_intersection':len(ids&oldids),'oversize_logical':sum_pf['oversize'],'unique_reusable_by_experiment':{k:len(usage[k]) for k in eligible},'max_potential_reused_unique':len(sources),'new_unique_if_all_eligible_reused':len(ids)-len(sources),'by_arm':arms},
      'archived_inputs_search':'Do not reorder the rubric and queries keys. JSON serialization order affects the actual prompt and the historical cache identity. Potential reuse has identical input bytes and a durable existing output, verified against its producing prediction lock; actual reuse is audited separately after lock.'}
    save('expected_requests.json',data)
    ds=[OUT/'protocol.json',OUT/'preflight.py',OUT/'expected_requests.json',ORIG/'generation.lock.json',ORIG/'evaluation_inputs.lock.json',ORIG/'predictions.lock.json',OLD_SCOPE/'predictions.lock.json',OLD_POOL/'predictions.lock.json',REF/'reference.lock.json',MAT/'materials.lock.json']
    save('audit_plan.lock.json',{'stage':'Independent expected-payload and cost-denominator freeze before inspection of new predictions.','files':{str(p.relative_to(REPO)):h(p) for p in ds}})
    print(data['counts']);return plans
if __name__=='__main__':run()
