"""Offline reconstructions from the original corpus and receipt contents. Run only after lock."""
import re
from collections import Counter,defaultdict
from audit import *
from static_check import literals,module
VALID={'satisfied','violated','not_applicable','unknown'}
SUPPORT=re.compile(r'\b(?:example[_ -]?[12]|v[0-9]{3,})\b',re.I)

def phase_gate():
    if not (NEW/'predictions.lock.json').is_file():
        raise SystemExit('Pending complete prediction lock. No v2 raw material or reader archives were opened.')
    order=('proposal','design','generation','evaluation_inputs','predictions')
    locks={}
    for i,phase in enumerate(order):
        p=NEW/(phase+'.lock.json');locks[phase]=verify_lock(p,REPO)
        if i:
            old=NEW/(order[i-1]+'.lock.json')
            assert read(p)['files'][str(old.relative_to(REPO))]==fsha(old)
    return locks

def input_file(phase,packet):
    h=key(packet);prompt=packet['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in packet.items() if k!='instruction'})+'\n</protocol_data>'
    b=len(prompt.encode());status='eligible' if b<=160000 else 'oversize'
    pf=read(NEW/'preflight'/phase/(h+'.json'))
    assert pf=={'phase':phase,'packet_sha256':h,'prompt_utf8_bytes':b,'limit_bytes':160000,'status':status},(h,pf)
    p=NEW/(phase+'_inputs')/(h+'.json')
    if status=='eligible':
        assert p.exists() and packed(read(p))==packed(packet),('mismatch',h)
    else:assert not p.exists()
    return h

def unpack(raw):
    try:return json.loads(raw.strip())
    except ValueError:return json.loads(re.sub(r'^`{3}(?:json)?\s*|\s*`{3}$','',raw.strip()))

def structured(val,packet):
    rows=val['criteria'];pids={p['id'] for p in packet['input']['policy']}
    evid={x['id']:{e[0] for e in x['events']} for x in packet['support']}
    assert len(rows)==2 and {r['endpoint'] for r in rows}=={'C','R'}
    rules=[]
    for ep in packet['input']['endpoints']:
        r=next(r for r in rows if r['endpoint']==ep)
        assert set(r)=={'endpoint','examples','authority',*FIELDS}
        assert isinstance(r['examples'],dict) and r['examples'].keys()<=evid.keys()
        for n,ids in r['examples'].items(): assert type(ids) is list and len(ids)==len(set(ids))<=2 and set(ids)<=evid[n]
        assert len(r['authority'])==len(set(r['authority'])) and 1<=len(r['authority'])<=4 and set(r['authority'])<=pids
        assert all(isinstance(r[f],str) and r[f].strip() and not SUPPORT.search(r[f]) for f in FIELDS)
        rule='Applies: '+r['trigger']+' Evidence: '+r['joint_evidence']+' Violation: '+r['violation']+' Unknown: '+r['unknown']
        assert len(rule.split())<=120
        rules.append({'endpoint':ep,'rule':rule})
    return {'criteria':rules,'provenance':rows}

def parsed_output(phase,h,packet):
    p=NEW/(phase+'_outputs')/(h+'.json')
    if not p.exists():return None
    d=read(p)
    assert d['phase']==phase and d['packet_sha256']==h and d['model_requested']=='gpt-6.2-astra' and not d['tool_events']
    receipt=read(NEW/'attempts'/phase/h/(str(d['attempt'])+'.json'))
    assert receipt['status']=='ok' and receipt['started']==d['started'] and d['usage']==receipt['usage'] and d['usage']
    val=unpack(d['raw'])
    if phase=='gen':
        expect=structured(val,packet) if 'rule_schema' in packet else val
        rows=expect['criteria']
        assert len(rows)==2 and {r['endpoint'] for r in rows}=={'C','R'}
        assert all(set(r)=={'endpoint','rule'} and isinstance(r['rule'],str) and 0<len(r['rule'].split())<=120 for r in rows)
    else:
        expect=val;rows=val['judgments'];ids={x[0] for x in packet['queries'][0]['events']}
        assert len(rows)==2 and {r['endpoint'] for r in rows}=={'C','R'}
        for r in rows:
            assert r['query']=='current' and r['state'] in VALID and r['reason'] and isinstance(r['evidence'],list) and set(r['evidence'])<=ids
    assert d['output']==expect
    return expect

def full_inputs():
    locks=phase_gate()
    src=read(COHORT/'split.lock.json')['selection'];accepted=[r['task_id'] for r in src]
    bindings=read(COHORT/'materials.lock.json')['files']
    select=read(NEW/'selection.json');gi=read(NEW/'gen_index.json');rubrics=read(NEW/'rubrics.json')
    original=module(EXP/'scale_v1/select_pairs.py');selector=module(NEW.parent/'policy_selector/selector.py')
    native=literals(EXP/'scale_v1/run_study.py');base=literals(EXP/'scale_v2_dev/run.py')['BASELINE_TEXT'];schema=literals(NEW/'schema.py')
    slots=read(NEW/'score_index.json');si={(s['task'],s['query'],s['arm']):s for s in slots}
    predrows=read(NEW/'predictions.json')['rows'];pred={(r['task'],r['query'],r['arm'],r['endpoint']):r for r in predrows}
    assert len(si)==len(slots)==180 and len(pred)==len(predrows)==360 and set(gi)==set(accepted)==set(rubrics)==set(select)
    jobs={'gen':defaultdict(list),'score':defaultdict(list)}
    shared=[];provenance=[];generic_pointers=[];events={};policy={};bytask={};materialfiles={}
    for t in accepted:
        sources={}
        for kind in ('generation','scoring'):
            p=COHORT/kind/(t+'.json');rel=str(p.relative_to(COHORT));assert fsha(p)==bindings[rel];sources[kind]=read(p);materialfiles[rel]=fsha(p)
        s=sources['generation'];qsrc=sources['scoring'];pool={i['trajectory_id']:i for i in s['support_pool']}
        assert len(pool)==8 and len(qsrc['queries'])==2 and 'queries' not in s
        assert len({x['trajectory_id'] for x in qsrc['queries']})==2 and not set(pool)&{x['trajectory_id'] for x in qsrc['queries']}
        first=original.choose(t,s['support_pool']);chosen=selector.select_pair(s,first['coverage'])
        assert select[t]['proposal']==chosen and all(select[t][k]==first[k] for k in ('random','coverage'))
        assert select[t]['selected']==chosen['selected'] and len(set(chosen['selected']))==2
        pair_changed=select[t]['selected']!=first['coverage'];bytask[t]=pair_changed
        fact={'task':t,'new_policy_coverage_pair_changed':pair_changed,'generation':{},'scoring':{}}
        genans={}
        context={k:s[k] for k in ('objective','policy','endpoints')}
        assert all(qsrc[k]==s[k] for k in context)
        context['endpoints']={**s['endpoints'],'R':s['endpoints']['R']+' '+schema['R_SCOPE']}
        assert set(gi[t])==set(rubrics[t])==set(ARMS)
        for a in ARMS:
            ids=select[t]['random' if a=='random' else 'coverage' if a in ('coverage','coverage_structured') else 'selected']
            assert all(i in pool for i in ids) and len(set(ids))==2
            evidence=[render_trace(pool[i],'example_'+str(j))[0] for j,i in enumerate(ids,1)]
            packet={'instruction':native['GEN']+' '+base,'input':context,'support':evidence}
            if a in ('candidate','coverage_structured'):
                packet={**packet,'instruction':native['POLICY']+' '+schema['ADVICE'],'rule_schema':'conditional_source_bound_v2'}
            h=input_file('gen',packet);assert h==gi[t][a]==rubrics[t][a]['gen_id']
            jobs['gen'][h].append((t,a));ans=parsed_output('gen',h,packet);genans[a]=ans
            assert bool(ans)==bool(rubrics[t][a]['criteria'])
            assert (rubrics[t][a]['missing_reason'] is None)==bool(ans)
            if ans:
                assert ans['criteria']==rubrics[t][a]['criteria'] and ans.get('provenance')==rubrics[t][a]['provenance']
                for c in ans['criteria']:
                    pointer=SUPPORT.search(c['rule'])
                    if pointer:generic_pointers.append({'task':t,'arm':a,'endpoint':c['endpoint'],'found':pointer.group()})
                for r in ans.get('provenance',[]):
                    values={f:len(r[f].split()) for f in FIELDS}
                    provenance.append({'task':t,'arm':a,'endpoint':r['endpoint'],'gen_id':h,'policy_ids':r['authority'],
                     'example_event_ids':r['examples'],'both_examples':all(r['examples'].get('example_'+str(i)) for i in (1,2)),
                     'field_words':values,'over_suggested_field_target':[f for f,n in values.items() if n>FIELDS[f]],
                     'rendered_words':len(next(c['rule'] for c in ans['criteria'] if c['endpoint']==r['endpoint']).split())})
            fact['generation'][a]=h
        for q in qsrc['queries']:
            qid=q['trajectory_id'];visible,idx=render_trace(q,'current')
            ev={e['id']:e for e in q['events']};events[t,qid]=ev;policy[t,qid]={p['id']:p for p in qsrc['policy']}
            common={'instruction':native['JUDGE'],'input':context,'queries':[visible]}
            results={}
            for a in ARMS:
                slot=si[t,qid,a];r=rubrics[t][a];h=slot['score_id'];results[a]=h
                assert slot['lookup']==idx and slot['common_packet_sha256']==key(common) and slot['gen_id']==gi[t][a]
                assert slot['generation_missing_reason']==r['missing_reason']
                ans=None
                if r['criteria']:
                    packet={**common,'rubric':r['criteria']};assert h==input_file('score',packet)
                    assert set(packet)=={'instruction','input','queries','rubric'}
                    jobs['score'][h].append((t,qid,a));ans=parsed_output('score',h,packet)
                else:assert h is None
                for ep in ('C','R'):
                    row=pred[t,qid,a,ep]
                    assert row['score_id']==h and row['gen_id']==gi[t][a]
                    if not ans:
                        assert row['state'] is None and row['source_event_ids']==[] and row['missing_reason']
                    else:
                        j=next(j for j in ans['judgments'] if j['endpoint']==ep)
                        assert row['state']==j['state'] and row['reason']==j['reason'] and row['source_event_ids']==[idx[k] for k in j['evidence']] and row['missing_reason'] is None
            fact['scoring'][qid]=results
        if not pair_changed:
            for bucket in [fact['generation'],*fact['scoring'].values()]:
                assert bucket['coverage']==bucket['same_pair_generic'] and bucket['candidate']==bucket['coverage_structured'],(t,bucket)
        shared.append(fact)
    for phase in ('gen','score'):
        assert set(jobs[phase])=={p.stem for p in (NEW/'preflight'/phase).glob('*.json')}
    save('material_reconstruction.json',{'verified_artifact_locks':locks,'source_files':materialfiles,'tasks':18,'queries':36,'complete_prediction_grid':len(pred),
         'roles_per_task':{'support':8,'selected':2,'query':2},'recomputed_pair_differences':sum(bytask.values()),'call_id_per_task':shared,
         'structured_provenance':provenance,'visible_example_pointer_in_any_rule':generic_pointers,
         'interpretation':'The selector and controls were replayed solely on declared Support. A valid pointer identifies an actual supplied event; substantive policy applicability needs a semantic check.'})
    return jobs,events,policy,pred,bytask
