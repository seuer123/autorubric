"""Independent raw receipts and cost reconciliation, gated by both published locks."""
from common import *
from design_audit import build
import re
def out(phase,i,p):
    f=RUN/(phase+'_outputs')/(i+'.json')
    if not f.exists():return None
    x=read(f);assert x['phase']==phase and x['packet_sha256']==i and x['model_requested']=='gpt-6.2-astra' and not x['tool_events']
    rec=read(RUN/'attempts'/phase/i/(str(x['attempt'])+'.json'))
    assert rec['status']=='ok' and rec['usage']==x['usage'] and rec['started']==x['started']
    raw=x['raw'].strip()
    if raw.startswith('```'):raw=raw.split('\n',1)[1].rsplit('```',1)[0].strip()
    val=json.loads(raw);assert val==x['output']
    if phase=='gen':
        assert len(val['criteria'])==2 and {r['endpoint'] for r in val['criteria']}=={'C','R'}
        assert all(set(r)=={'endpoint','rule'} and 0<len(r['rule'].split())<=120 for r in val['criteria'])
    else:
        assert len(val['judgments'])==2 and {r['endpoint'] for r in val['judgments']}=={'C','R'}
        ids={e[0] for e in p['queries'][0]['events']}
        assert all(r['query']=='current' and r['reason'] and r['state'] in ('satisfied','violated','unknown','not_applicable') and set(r['evidence'])<=ids for r in val['judgments'])
    return val
def jobs():
    gate();tasks=build()
    judge=source(EXP/'scale_v1/run_study.py',['JUDGE'])[0]
    slots=read(RUN/'score_index.json');si={(s['task'],s['query'],s['arm']):s for s in slots}
    predictions=read(RUN/'predictions.json')['rows'];pred={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in predictions}
    assert len(si)==len(slots)==90 and len(pred)==len(predictions)==180
    jobs={'gen':defaultdict(list),'score':defaultdict(list)};origin={};shared=[];events={}
    sealed=read(RUN/'rubrics.json')
    for t,z in tasks.items():
        rules={}
        for a in ARMS:
            i=z['gen_hash'][a];jobs['gen'][i].append((t,a));r=sealed[t][a]
            gf=RUN/'gen_inputs'/(i+'.json');p=read(gf) if gf.is_file() else None
            v=out('gen',i,p) if p else None;rules[a]=v['criteria'] if v else None
            assert r['gen_id']==i and r['criteria']==rules[a] and (r['failure'] is None)==bool(v)
        for q in z['source_ref_meta']:
            src=FORM/q['path'];assert h(src)==q['sha256']
            query=read(src);assert set(query)=={'query','endpoints','policy'} and query['policy']==z['context']['policy'] and query['endpoints']['C']==z['context']['endpoints']['C'] and query['endpoints']['R']+source(RUN/'run.py',['SUFFIX'])[0]==z['context']['endpoints']['R']
            tr,index=display(query['query'],'current');base=dict(instruction=judge,input=z['context'],queries=[tr])
            qid=q['blind_query_alias'];events[t,qid]={e['id']:e for e in query['query']['events']}
            ids={}
            for a in ARMS:
                slot=si[t,qid,a];assert slot['gen_id']==z['gen_hash'][a] and slot['lookup']==index and slot['common_packet']==key(base)
                assert slot['generation_missing']==sealed[t][a]['failure'];answer=None;i=slot['score_id'];ids[a]=i
                if rules[a]:
                    pkt={**base,'rubric':rules[a]};assert i==checked_input('score',pkt);jobs['score'][i].append((t,qid,a))
                    answer=out('score',i,pkt)
                else:assert not i
                for ep in ('C','R'):
                    result=pred[t,qid,ep,a];assert result['score_id']==i
                    if not answer:assert result['state'] is None and result['missing_reason'] and not result['source_event_ids']
                    else:
                        row=next(j for j in answer['judgments'] if j['endpoint']==ep)
                        assert row['reason']==result['reason'] and row['state']==result['state'] and [index[e] for e in row['evidence']]==result['source_event_ids'] and result['missing_reason'] is None
            for a in ARMS:
                for b in ARMS:
                    if z['ordered_pairs'][a]==z['ordered_pairs'][b]:
                        assert ids[a]==ids[b]
                        for ep in ('C','R'):
                            assert {k:v for k,v in pred[t,qid,ep,a].items() if k!='arm'}=={k:v for k,v in pred[t,qid,ep,b].items() if k!='arm'}
            shared.append({'task':t,'query':qid,'common_query_sha256':key(base),'score_ids':ids})
    cost=read(RUN/'costs.json');comp={}
    for ph,identities in jobs.items():
        assert set(identities)=={p.stem for p in (RUN/'preflight'/ph).glob('*.json')};details={}
        for i,pos in identities.items():
            pf=read(RUN/'preflight'/ph/(i+'.json'))
            rs=sorted((RUN/'attempts'/ph/i).glob('*.json'));count=Counter();u=Counter();assert len(rs)<=2
            assert [int(p.stem) for p in rs]==list(range(1,len(rs)+1))
            for r in map(read,rs):
                count['attempts']+=1;count['failures']+=r['status']!='ok';count['prompt_bytes']+=pf['prompt_utf8_bytes']
                count['tool_events']+=len(r.get('tool_events',[]));count['no_usage']+=not r.get('usage');u.update(r.get('usage',{}))
            if pf['status']=='oversize':assert not rs
            elif not (RUN/(ph+'_outputs')/(i+'.json')).exists():assert len(rs)==2 or (RUN/'exceptions'/ph/(i+'.json')).exists()
            details[i]={'origin':'new','status':pf['status'],'counts':dict(count),'usage':dict(u)}
        def total(pids):
            cc=Counter();us=Counter()
            for i in pids:cc.update(details[i]['counts']);us.update(details[i]['usage'])
            return {'jobs':len(pids),'counts':dict(cc),'usage':dict(us)}
        physical=total(list(identities));logical={a:total([i for i,p in identities.items() for k in p if k[-1]==a]) for a in ARMS}
        verify={'jobs':details,'logical_by_arm':logical,'new_physical':physical,'physical_union':physical,'inherited_physical':total([])}
        assert verify==cost[ph];comp[ph]={'unique':physical,'logical':logical,'shared_positions':sum(len(x)-1 for x in identities.values()),
          'unique_job_memberships':identities,'logical_positions':9*len(ARMS)*(1 if ph=='gen' else 2)}
    save('input_and_cost_reconstruction.json',{'study_locks':{n:h(RUN/(n+'.lock.json')) for n in ('method','design','generation','evaluation_inputs','predictions','analysis')},'cost':comp,'score_mapping':shared})
    return tasks,pred,events,si

def labels(tasks,events):
    path=REF/'labels.json';hashes=read(REF/'reference.lock.json')['files']
    assert h(path)==hashes[str(path.relative_to(REPO))]
    # Avoid JSON-decoding any reference row outside the nine permitted IDs.
    body=path.read_bytes();marks=list(re.finditer(rb'(?m)^    \{\n      "task": "([^"]+)",$',body));assert len(marks)==188
    result={}
    for mo in marks:
        t=mo[1].decode()
        if t not in tasks:continue
        start=mo.start()+4;stop=body.index(b'\n    }',mo.end())+6
        row=json.loads(body[start:stop]);k=(t,row['query'],row['endpoint']);assert (t,row['query']) in events and k not in result
        result[k]=row
    assert len(result)==36
    return result
