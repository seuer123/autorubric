"""Build only the 24 registered shared-projection Support views, with independent source address audits."""
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import argparse,json,re,sys,time
from urllib.error import URLError,HTTPError
from sources import BASE,HERE,prior_support,authorize,compact,pretty,sha,store
from evidence import bind_citations
sys.path.insert(0,str(BASE));import archive_view as shared

def with_retry(loc,kind,task):
    for attempt in range(3):
        try:return shared.source(loc,kind,task)
        except (URLError,HTTPError,TimeoutError) as e:
            if attempt==2 or isinstance(e,HTTPError) and e.code not in (408,429,500,502,503,504):raise
            time.sleep(attempt+1)

def role_packet(t,slot,loc,prompt,proof_prompt,declared,old):
    role=loc['source_role'];src=authorize(t,role,loc,declared,old);hist,proof=with_retry(src,'trace',t)
    p=shared.project(t,slot,prompt,hist);raw=compact(p);assert raw==shared.compact(p) and len(raw)<=56_000
    events=p['view']['events'];assert p['view']['id']==p['slot']==slot and p['task']==t and len(events)==len(hist)
    native={e['id']:e for e in hist};tokens={v[0] for v in events};assert len(tokens)==len(events)
    citations=[]
    for v in events:
        alias,actor,fields=v;assert re.fullmatch(r'e[0-9]+',alias);eid=int(alias[1:]);assert alias==shared.address(eid)
        n=native[eid];assert fields['kind']==(n.get('observation') if 'observation' in n else n.get('action'))
        if 'for' in fields:
            assert 'observation' in n
            if fields['for'] is not None:
                assert isinstance(n.get('cause'),int) and fields['for']==shared.address(n['cause']) and fields['for'] in tokens and n['cause']<eid
        citations.append((alias,eid,v))
    evidence=bind_citations(hist,citations,src['blob']);assert not evidence['native_ids_not_present_in_model_view']
    norm=sha('\n'.join(x.strip() for x in prompt.splitlines() if x.strip()).encode())
    assert p['normalized_prompt_sha256']==norm and all(x in tokens for x in p['protocol']['same_task_prompt_receipts'])
    assert p['protocol']['same_task_prompt_receipts'];assert p['protocol']['original_native_event_count']==len(hist)
    pth=HERE/'packets'/t/(slot+'.json');w=HERE/'bindings'/t/(slot+'.json');store(pth,raw);eb=compact(evidence);store(w,eb)
    return {'task':t,'slot':slot,'source_role':role,'source_provider':loc['provider'],'packet':str(pth.relative_to(BASE)),'evidence':str(w.relative_to(BASE)),'objective_sha256':sha(p['objective'].encode()),'normalized_prompt_sha256':norm,'prompt_git_blob':proof_prompt['blob'],'prompt_sha256':proof_prompt['source_sha256'],'public_prompt_bytes':proof_prompt['size'],'source_git_blob':src['blob'],'source_sha256':proof['source_sha256'],'source_compressed_bytes':src['size'],'source_decoded_sha256':proof['decoded_sha256'],'source_decoded_bytes':proof['decoded_bytes'],'packet_sha256':sha(raw),'evidence_sha256':sha(eb),'compact_bytes':len(raw),'event_count':len(events),'clipped_payloads':p['protocol']['clipped_payloads'],'origin_bound_prompt_readback_ids':p['protocol']['same_task_prompt_receipts']}

def main(reg,projhash):
    assert sha((BASE/'archive_view.py').read_bytes())==projhash and sha((BASE/'registration.lock.json').read_bytes())==reg
    assignments=shared.lane('support',reg);assert len(assignments)==len({(t,s) for t,s,_,_ in assignments})==24
    old=prior_support();declared=defaultdict(dict);bytask=defaultdict(list)
    for t,slot,prompt,loc in assignments:
        assert t in old and slot!='Q1' and loc['source_role'] in old[t] and loc['source_role'] not in declared[t]
        declared[t]['prompt']=prompt;declared[t][loc['source_role']]=loc;bytask[t].append((slot,loc))
    assert len(bytask)==8 and all(set(v)==set(old[t]) for t,v in declared.items());rows=[]
    for t,roles in bytask.items():
        pl=authorize(t,'prompt',declared[t]['prompt'],declared,old);body,proof=with_retry(pl,'prompt',t)
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs=[pool.submit(role_packet,t,s,l,body,proof,declared,old) for s,l in roles];rows.extend(j.result() for j in jobs)
        print(t,len(roles),flush=True)
    rows.sort(key=lambda r:(r['task'],r['slot']));out={'registration_sha256':reg,'projection_sha256':projhash,'scope':'support','rows':rows,'successful_public_prompt_response_count':len(bytask),'successful_trace_response_count':len(rows),'full_downloaded_payload_bytes':sum(v['source_compressed_bytes'] for v in rows)+sum(next(v['public_prompt_bytes'] for v in rows if v['task']==t) for t in bytask)};store(HERE/'manifest.json',pretty(out))
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--registration-sha',required=True);ap.add_argument('--projection-sha',required=True);a=ap.parse_args();main(a.registration_sha,a.projection_sha)
