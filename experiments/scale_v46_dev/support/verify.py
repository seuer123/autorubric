"""Offline replay of the v46 Support role/packet/source-binding ledger, including any failures."""
import argparse,json
from collections import Counter
from provenance import HERE,BASE,ARCHIVE_SHA,sha,compact,pretty,store,prior_inventory,support_source
from driver import assignments

def replay():
    p=HERE/'manifest.json';m=json.loads(p.read_bytes());allowed,mh=assignments(m['registration_sha256']);protect,lookup=prior_inventory();rows=m['rows'];assert len(rows)==40 and len({(r['task'],r['slot']) for r in rows})==40 and len(allowed)==10 and set(allowed)<=protect and mh==m['registration_json_sha256']
    bounds=[];nclip=ne=0;pas=[];fails=[]
    for r in rows:
        t,s=r['task'],r['slot'];src,ix=support_source(t,s,allowed[t][s],allowed,lookup)
        assert src['blob']==r['source_git_blob'] and src['size']==r['registered_compressed_bytes'] and r['source_provider']==ix['provider']
        if 'action_kinds' in r:assert sha(compact(r['action_kinds']))==r['native_action_sequence_sha256']
        if r['status']=='failed':
            assert r['failure_stage'] and r['failure_reason'];fails.append([t,s,r['failure_stage'],r['failure_reason']]);continue
        assert r['status']=='ok';l=BASE/r['packet'];f=BASE/r['evidence'];assert l.resolve().is_relative_to(HERE) and f.resolve().is_relative_to(HERE);b=l.read_bytes();w=f.read_bytes();pkt=json.loads(b);proof=json.loads(w)
        assert sha(b)==r['packet_sha256'] and sha(w)==r['evidence_sha256'] and compact(pkt)==b and len(b)==r['compact_bytes']<=56000
        assert pkt['task']==t and pkt['slot']==pkt['view']['id']==s and proof['source_git_blob']==src['blob']
        assert pkt['normalized_prompt_sha256']==r['normalized_prompt_sha256'] and r['origin_bound_prompt_readback_ids']==pkt['protocol']['same_task_prompt_receipts'] and r['origin_bound_prompt_readback_ids']
        ev=pkt['view']['events'];en=proof['events'];assert len(ev)==len(en)==r['event_count']==r['native_event_count']
        for e in ev:
            k,role,data=e;n=en[k];assert k=='e'+str(n['native_id']).zfill(3) and n['native_kind']==data['kind'] and sha(compact(e))==n['projected_event_sha256'];
            if data.get('for') is not None:assert data['for']=='e'+str(n['native_cause']).zfill(3) and data['for'] in en
        for key in r['origin_bound_prompt_readback_ids']:assert en[key]['native_type']=='observation' and en[key]['origin_agrees']
        ne+=len(ev);nclip+=pkt['protocol']['clipped_payloads'];pas.append(r);bounds.extend([l,f])
    assert m['success_count']==len(pas) and len(pas)+len(fails)==40
    for t in allowed:
        rs=[r for r in rows if r['task']==t];assert len(rs)==4;assert m['tasks'][t]['distinct_native_action_sequence_sha256']==len({r['native_action_sequence_sha256'] for r in rs if 'native_action_sequence_sha256' in r})
    return m,bounds,{'registered_tasks':10,'registered_support_roles':40,'ready':len(pas),'failed':fails,'ready_per_task_histogram':dict(sorted(Counter(x['successes'] for x in m['tasks'].values()).items())),'compact_bytes_range':[min((r['compact_bytes'] for r in pas),default=None),max((r['compact_bytes'] for r in pas),default=None)],'sum_compact_bytes':sum(r['compact_bytes'] for r in pas),'all_ready_native_event_addresses':ne,'clipped_payloads':nclip,'packets_with_clipped_payloads':sum(r['clipped_payloads']>0 for r in pas),'fully_paired_tool_actions_by_role':sum(r.get('all_actions_have_one_nonempty_observation',False) for r in rows),'strict_all_events_paired_by_role':sum(r.get('all_events_strictly_paired',False) for r in rows),'explicit_finish_by_role':sum(r.get('explicit_final_finish',False) for r in rows),'tasks_with_four_distinct_native_action_sequences':sum(x['distinct_native_action_sequence_sha256']==4 for x in m['tasks'].values()),'source_compressed_bytes':m['received_compressed_trace_bytes'],'full_successful_downloaded_source_bytes':m['full_downloaded_payload_bytes'],'query_or_evaluator_bodies':0,'model_calls':0}
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--seal',action='store_true');a=ap.parse_args();m,files,stats=replay();fixed=[HERE/f for f in ('driver.py','provenance.py','projection.py','verify.py','README.md','manifest.json')];lock={'registration_sha256':m['registration_sha256'],'projection_sha256':ARCHIVE_SHA,'files':{str(f.relative_to(HERE)):sha(f.read_bytes()) for f in fixed+files},'counts':stats}
    if a.seal:store(HERE/'delivery.lock.json',pretty(lock))
    assert (HERE/'delivery.lock.json').read_bytes()==pretty(lock);print(json.dumps(stats))
