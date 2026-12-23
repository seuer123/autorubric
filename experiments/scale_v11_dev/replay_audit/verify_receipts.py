"""Full fixed census and physical-vs-logical cost reconciliation. No network or model clients."""
from preflight import *
VALID={'satisfied','violated','unknown','not_applicable'}
STAGES=('method','evaluation_inputs','predictions')
def required():
    if not (NEW/'predictions.lock.json').exists():
        raise SystemExit('Waiting for all 752 positions to be sealed. No replay forecasts or historical labels loaded.')
    for n in STAGES:verify(NEW/(n+'.lock.json'),REPO)

def new_design():
    if not (NEW/'evaluation_inputs.lock.json').exists():raise SystemExit('Waiting for frozen score index')
    verify(NEW/'evaluation_inputs.lock.json',REPO)
    exp=read(OUT/'expected_requests.json')['inputs'];original=read(ORIG/'score_index.json');slots=read(NEW/'score_index.json')
    assert len(exp)==len(slots)==376 and len(original)==376
    it={(r['task'],r['query'],r['arm']):r for r in exp};ii={(r['task'],r['query'],r['arm']):r for r in original}
    seen=set();phys={};eligible=defaultdict(list);summary=Counter();ph=defaultdict(Counter)
    for row in slots:
        coord=(row['task'],row['query'],row['arm']);assert coord not in seen;seen.add(coord)
        e=it[coord];o=ii[coord];score=row['score_id']
        assert row=={**o,'score_id':e['aligned_hash'],'old_score_id':o['score_id']}
        if not score:continue
        eligible[score].append(coord);p=NEW/'score_inputs'/(score+'.json');old=ORIG/'score_inputs'/(o['score_id']+'.json')
        expected=aligned(read(old),suffix());assert key(expected)==score and wire(expected)==wire(read(p)) and dump(expected)==dump(read(p))
        if score in phys:continue
        pf=read(NEW/'preflight/score'/(score+'.json'))
        assert pf['prompt_utf8_bytes']==len(wire(expected))==e['wire_bytes'] and pf['status']=='eligible' and pf['limit_bytes']==160000
        lineage=read(NEW/'lineage/score'/(score+'.json'));assert lineage['id']==score
        if lineage['origin']=='inherited':
            assert lineage['source'] in (str(OLD_SCOPE.relative_to(REPO)),str(OLD_POOL.relative_to(REPO)))
            past=REPO/lineage['source'];tag='scope' if past==OLD_SCOPE else 'pool'
            assert tag in e['sources_with_exact_eligible_receipt'] and (past/'score_inputs'/(score+'.json')).read_bytes()==p.read_bytes()
            assert lineage['input_sha256']==h(p)
            for fname,digest in lineage['receipt_sha256'].items():
                assert h(NEW/fname)==h(past/fname)==digest
            assert str(Path('score_outputs')/(score+'.json')) in lineage['receipt_sha256'] and any(Path(n).parts[:2]==('attempts','score') for n in lineage['receipt_sha256'])
        else:
            assert lineage=={'origin':'new','phase':'score','id':score};assert not e['sources_with_exact_eligible_receipt']
        phys[score]={'pf':pf,'origin':lineage['origin']};summary[lineage['origin']]+=1
    assert seen==set(it) and set(phys)=={p.stem for p in (NEW/'score_inputs').glob('*.json')}
    assert not list((NEW/'gen_inputs').glob('*.json')) and not list((NEW/'attempts/gen').glob('*/*.json'))
    save('actual_preflight.json',{'design_lock_sha256':h(NEW/'evaluation_inputs.lock.json'),'logical_planned':len(slots),
       'logical_available':sum(len(p) for p in eligible.values()),'distinct':len(phys),'by_receipt_origin':dict(summary),'prior_generation_ids_unchanged':True,
       'all_serialized_score_inputs_except_R_suffix_exact':True,'actual_new_generation_calls':0})
    return slots,phys,eligible

def raw_score(root,score,pkt):
    fname=root/'score_outputs'/(score+'.json')
    if not fname.exists():return None
    rec=read(fname);assert rec['phase']=='score' and rec['packet_sha256']==score and rec['model_requested']=='gpt-6.2-astra' and not rec['tool_events']
    raw=rec['raw'].strip()
    if raw.startswith('```') and raw.endswith('```'):raw=raw.split('\n',1)[1].rsplit('```',1)[0].strip()
    val=json.loads(raw);assert val==rec['output']
    rows=val['judgments'];assert len(rows)==2 and {r['endpoint'] for r in rows}=={'C','R'}
    visible={r[0] for r in pkt['queries'][0]['events']};assert all(r['query']=='current' and r['state'] in VALID and r['reason'] and isinstance(r['evidence'],list) and set(r['evidence'])<=visible for r in rows)
    a=read(root/'attempts/score'/score/(str(rec['attempt'])+'.json'))
    assert a['status']=='ok' and a['usage']==rec['usage'] and a['started']==rec['started'] and rec['usage']
    return val

def totals(jobs,ids):
    c=Counter();u=Counter()
    for i in ids:c.update(jobs[i]['counts']);u.update(jobs[i]['usage'])
    return {'jobs':len(ids),'counts':dict(c),'usage':dict(u)}
def actual():
    required();slots,info,logical=new_design();details={};answers={};lc=Counter();failure_types=Counter()
    for i,reg in info.items():
        r=reg['pf'];p=read(NEW/'score_inputs'/(i+'.json'));response=raw_score(NEW,i,p)
        ap=sorted((NEW/'attempts/score'/i).glob('*.json'));assert len(ap)<=2 and [int(v.stem) for v in ap]==list(range(1,len(ap)+1))
        c=Counter();u=Counter()
        for f in ap:
            attempt=read(f);c['attempts']+=1;c['failures']+=attempt['status']!='ok';c['no_usage']+=not attempt.get('usage');c['tool_events']+=len(attempt.get('tool_events',[]))
            c['prompt_bytes']+=r['prompt_utf8_bytes'];u.update(attempt.get('usage',{}))
            if attempt['status']!='ok':failure_types[attempt.get('error','no error provided')]+=1
        assert sum(read(x)['status']=='ok' for x in ap)==int(response is not None)
        if not response:assert len(ap)==2 or (NEW/'exceptions/score'/(i+'.json')).exists()
        details[i]={'origin':reg['origin'],'status':r['status'],'counts':dict(c),'usage':dict(u)};answers[i]=response
    rows=read(NEW/'predictions.json')['rows'];pred={(r['task'],r['query'],r['endpoint'],r['arm']):r for r in rows}
    assert len(rows)==len(pred)==752
    for s in slots:
        i=s['score_id'];old_i=s['old_score_id'];ans=answers.get(i)
        for ep in ('C','R'):
            r=pred[s['task'],s['query'],ep,s['arm']];assert r['gen_id']==s['gen_id'] and r['score_id']==i and r['old_score_id']==old_i
            if not ans:
                assert r['state'] is None and not r['source_event_ids'] and r['missing_reason'] and r['reason'] is None
                if s['generation_missing_reason']:assert r['missing_reason']==s['generation_missing_reason']
            else:
                j=next(x for x in ans['judgments'] if x['endpoint']==ep)
                assert r['state']==j['state'] and r['reason']==j['reason'] and r['source_event_ids']==[s['event_lookup'][v] for v in j['evidence']] and r['missing_reason'] is None
            lc[r['missing_reason'] or 'completed']+=1
    billed=read(NEW/'costs.json')
    expected={'physical_union':totals(details,list(details)),'new_physical':totals(details,[i for i,z in details.items() if z['origin']=='new']),
        'inherited_physical':totals(details,[i for i,z in details.items() if z['origin']=='inherited']),
        'logical_by_arm':{a:totals(details,[s['score_id'] for s in slots if s['arm']==a and s['score_id']]) for a in ARMS}}
    assert all(billed[k]==v for k,v in expected.items()) and billed['jobs']==details and billed['generation_new']==0 and billed['historical_cost_sha256']==h(ORIG/'costs.json')
    oldcost=read(ORIG/'costs.json')
    historical={stage:{'recorded_physical':oldcost[stage]['physical_union'],'logical_per_arm':{a:oldcost[stage][a] for a in ARMS}} for stage in ('gen','score')}
    summary={'recomputed_replay':expected,'original_historical_not_new_cost':historical,'prediction_census':dict(lc),
       'failed_attempts_reported_error':dict(failure_types),'unassigned_scoring_positions_due_to_original_generation':sum(s['score_id'] is None for s in slots),
       'within_run_reused_logical_positions':sum(len(ps)-1 for ps in logical.values()),'source_scope_reused_physical':expected['inherited_physical']['jobs'],
       'status':'all planned positions retained; valid response means successful pipeline reading rather than benchmark success; citations checked against the correct single Query.'}
    save('verified_costs.json',summary)
    return pred,slots
if __name__=='__main__':actual()
