"""Rebuild model inputs, state rows, budget receipts and paired points independently of the analysis."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from math import isclose
import sys
from compare_transfer import RUN,MAT,REF,SOURCE,EXP,REPO,KNOWN,ARMS,PAIRS,verify_gate,load,save,sha,cell
from study_io import key,packed

def same(a,b):return a is b if a is None or b is None else isclose(a,b,abs_tol=1e-12)
def verify():
    verify_gate()
    from compare_transfer import imp
    wrapper=imp('telecom_forecast_runner',RUN/'run.py')
    lib=wrapper.lib
    roles=load(MAT/'role_index.json')['tasks'];sources=load(MAT/'source_roles.json')['rows'];ai=load(RUN/'gen_index.json');si=load(RUN/'score_index.json')
    gen=load(RUN/'rubrics.json');predrows=load(RUN/'predictions.json')['rows'];pgrid={(cell(r),r['arm']):r for r in predrows}
    query_hash=load(RUN/'common_query_hashes.json');selected=load(RUN/'selection.json')
    slots={(r['task'],r['query'],r['arm']):r for r in si};assert len(slots)==120 and len(pgrid)==240
    rawids=set();group_sizes=Counter();word_max=0;preflights=Counter();meters={}
    def verifyinput(phase,h,obj):
        path=RUN/(phase+'_inputs')/(h+'.json');assert key(obj)==h and obj==load(path)
        pf=load(RUN/'preflight'/phase/(h+'.json'));assert pf['packet_sha256']==h
        preflights[phase]=max(preflights[phase],pf['prompt_utf8_bytes'])
        assert pf['limit_bytes']==160000 and pf['prompt_utf8_bytes']<=160000 and pf['status']=='eligible'
        out=RUN/(phase+'_outputs')/(h+'.json')
        if not out.exists():
            a=list((RUN/'attempts'/phase/h).glob('*.json'));assert len(a)==2 and all(load(x)['status']!='ok'for x in a);return None
        receipt=load(out);value=lib.checked(receipt['raw'],phase,obj);assert receipt['packet_sha256']==h and receipt['output']==value and not receipt.get('tool_events')
        return value
    for rr in roles:
        task=rr['task_alias'];group_sizes[rr['prefix']]+=1;gp=MAT/rr['generation']['path'];g=load(gp)
        assert sha(gp)==rr['generation']['sha256'] and len(g['support_pool'])==4
        pool={s['trajectory_id']:s for s in g['support_pool']};sv=[s for s in sources if s['task_alias']==task]
        assert len(sv)==6 and len({r['submission']for r in sv})==2
        assert {x['trial']for x in sv if x['role']=='query'}=={2} and {x['trial']for x in sv if x['role']=='support'}=={0,1}
        for x in sv:assert x['source_record_sha256']not in rawids;rawids.add(x['source_record_sha256'])
        ss=selected[task];generic=None;data={n:g[n]for n in ('objective','policy','endpoints')}
        for arm in ARMS:
            h=ai[task][arm]
            if arm=='scope_only':
                assert h is None and gen[task][arm]['criteria']==lib.scope_only(g['endpoints']);continue
            choices=ss[arm]if arm in ('random','coverage')else ss['proposal']['selected'];raw=[pool[k]for k in choices]
            support=[wrapper.engine.frozen.evidence(r,'example_'+str(i))[0]for i,r in enumerate(raw,1)]
            obj={'instruction':lib.wk.GEN+' '+lib.shared.BASELINE_TEXT,'input':data,'support':support}
            if arm=='same_pair_direct':generic=obj
            if arm=='candidate':
                assert obj==generic
                obj=lib.candidate_packet(obj,choices,raw,ss['proposal'])
            output=verifyinput('gen',h,obj)
            ruled=gen[task][arm]['criteria']
            if output is None:assert ruled is None or ruled==[]
            else:
                expected=lib.assemble(obj,output) if arm=='candidate' else output['criteria']
                assert ruled==expected
                word_max=max(word_max,max(len(r['rule'].split())for r in ruled))
        for scope in rr['reference']:
            q=scope['blind_query_alias'];qp=MAT/scope['path'];d=load(qp)
            assert sha(qp)==scope['sha256'] and d['policy']==g['policy'] and d['endpoints']==g['endpoints']
            trace,ids=wrapper.engine.frozen.evidence(d['query'],'current')
            master=dict(instruction=lib.wk.JUDGE,input=data,queries=[trace]);assert key(master)==query_hash[task+'|'+q]
            for arm in ARMS:
                s=slots[task,q,arm];assert ids==s['event_lookup']
                rules=gen[task][arm]['criteria'];h=s['score_id'];value=None
                if rules:
                    req=dict(instruction=lib.wk.JUDGE,input=data,rubric=rules,queries=[trace]);value=verifyinput('score',h,req)
                if value:
                    for j in value['judgments']:
                        y=pgrid[(task,q,j['endpoint']),arm];assert y['state']==j['state'] and y['source_event_ids']==[ids[i]for i in j['evidence']] and y['reason']==j['reason']
                else:assert all(pgrid[(task,q,e),arm]['state'] is None and pgrid[(task,q,e),arm]['missing_reason'] for e in ('C','R'))
    assert word_max<=120 and len(rawids)==72
    costs=load(RUN/'costs.json')
    for phase,ids in [('gen',[h for gp in ai.values()for h in gp.values()if h]),('score',[s['score_id']for s in si if s['score_id']])]:
        c=Counter();u=Counter()
        for h in set(ids):
            fs=list((RUN/'attempts'/phase/h).glob('*.json'));assert 1<=len(fs)<=2
            for p in fs:
                a=load(p);c.update(attempts=1,failures=int(a['status']!='ok'),no_usage=int(not a.get('usage')));u.update(a.get('usage')or {})
        v=costs[phase]['physical_union'];assert len(set(ids))==v['jobs'] and all(c[k]==v['counts'].get(k,0)for k in c) and all(u[k]==v['usage'].get(k,0)for k in u)
        meters[phase]={'logical_nonmissing_request_ids':len(ids),'distinct_requests':len(set(ids)),'attempts':dict(c),'usage':dict(u)}
    out=load(RUN/'results.json');joined=load(RUN/'joined.json')['rows'];orig={cell(r):r for r in load(REF/'labels.json')['rows']};fields={cell(r):r for r in load(SOURCE/'cells.json')['rows']}
    assert len(joined)==len(orig)==len(fields)==48
    for rr in roles:
        for q in rr['reference']:
            data=load(MAT/q['path']);eids={e['id']for e in data['query']['events']};pol={s['id']for s in data['policy']}
            for endpoint in ('C','R'):
                k=rr['task_alias'],q['blind_query_alias'],endpoint
                ref=orig[k];src=fields[k]
                assert set(src['event_ids'])<=eids and set(src['policy_ids'])<=pol
                assert src['source_sha256']==q['sha256']
                assert ref['material']==sha(REF/'inputs'/(q['blind_query_alias']+'.json'))
    for source in ('primary','initial_two_agree','source_checked_full_endpoints_only','primary_on_same_source_known_cells'):
        for endpoint in ('all','C','R'):
            strata=out['results'][source+'_'+endpoint]
            rr={}
            for k,l in orig.items():
                if endpoint!='all'and k[-1]!=endpoint:continue
                if source in ('source_checked_full_endpoints_only','primary_on_same_source_known_cells') and fields[k]['state'] not in KNOWN:continue
                r=l['state']
                if source=='initial_two_agree'and ['first','second']not in l['agreeing_pairs']:r='unknown'
                if source=='source_checked_full_endpoints_only':r=fields[k]['state']
                rr[k]=r
            assert strata['n']==len(rr)
            for arm in ARMS:
                z=strata['arms'][arm]['counts']
                assert z['positives']==sum(v=='violated'for v in rr.values()) and z['nonviolations']==sum(v in ('satisfied','not_applicable')for v in rr.values())
                assert z['misses']==sum(r=='violated'and pgrid[k,arm]['state']!='violated'for k,r in rr.items())
                assert z['false_penalties']==sum(r in ('satisfied','not_applicable') and pgrid[k,arm]['state']=='violated'for k,r in rr.items())
            for a,b in PAIRS:
                c=strata['contrasts'][a+'_vs_'+b]
                for harm in [False,True]:
                    name='extra_false_penalty' if harm else 'miss_reduction';vals=defaultdict(list)
                    for k,r in rr.items():
                        if not (r in ('satisfied','not_applicable')if harm else r=='violated'):continue
                        aa=pgrid[k,a]['state']=='violated';bb=pgrid[k,b]['state']=='violated'
                        vals[k[0]].append(int(aa)-int(bb))
                    diffs={k:mean(v)for k,v in vals.items()}
                    assert c[name]['task_differences']==diffs and same(c[name]['point'],mean(diffs.values())if diffs else None)
    save(RUN/'independent_check.json',{'prediction_lock':sha(RUN/'predictions.lock.json'),'reference_lock':sha(REF/'reference.lock.json'),'analysis_lock':sha(RUN/'analysis.lock.json'),'reconstructed_4_available_generators_plus_template_per_task':len(ai),'query_master_packets':len(query_hash),'paired_arms_per_query':5,'scores_replayed':240,'raw_source_digests_unique':len(rawids),'prefix_sizes':dict(group_sizes),'maximum_rule_words':word_max,'maximum_prompt_bytes':dict(preflights),'budget':load(RUN/'protocol.json')['budget'],'source_scope':'Per-endpoint event IDs and policy anchors validated; does not relabel model or independent source judgments. Optional independent CI draws are not repeated; the frozen formal interval source is hash-pinned.','meters':meters})
    print('verified',sha(RUN/'independent_check.json'))
if __name__=='__main__':verify()
