"""Offline verification of public norms, source roles, visible temporality, and fixed selection."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from hashlib import sha256
import json,re
H=Path(__file__).resolve().parent
def ld(f):return json.loads((H/f).read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def put(f,d):
    b=(json.dumps(d,indent=2,sort_keys=True,ensure_ascii=False)+'\n').encode();p=H/f
    if p.exists():assert b==p.read_bytes()
    else:p.write_bytes(b)
def run():
    sel=ld('selection.lock.json');ro=ld('role_index.json');src=ld('source_roles.json')['rows'];ep=ld('reference_design/protocol.json')['endpoints']
    registry=ld('source_scenarios.json');assert not registry['within_selected'] and not registry['selected_vs_earlier']
    bank=H.parents[1]/'scale_v2_dev/bank_next_dev';meta=json.loads((bank/'retrieval/corpus_manifest.json').read_bytes());rev=meta['revision']
    allmeta={x['sha256']:x for x in meta['files'] if x['scope']=='routine_candidate'};docsroot=Path('/private/tmp/ar-banking-scope-fc0055d/corpus')
    queries=set();traces=set();full={};digests=set();sums=Counter();structure=[];policybytask={};entr=ld('document_evidence.json')['rows']
    for t in ro['tasks']:
        group=[r for r in src if r['task_alias']==t['task_alias']]
        assert len(group)==6 and len({r['record_id'] for r in group})==6 and len({r['native_sha256'] for r in group})==6 and len({r['visible_sequence_sha256'] for r in group})==6
        assert [(r['role'],r['trial']) for r in group]==[('Support',0),('Support',1),('Support',0),('Support',1),('Query',2),('Query',2)]
        for rr in ('Support','Query'):assert len({r['submission'] for r in group if r['role']==rr})==2
        g=ld(t['generation']['path']);assert set(g)=={'objective','policy','endpoints','task_id','support_pool'} and t['task_alias']==g['task_id']
        probes=[(t['generation'],g['support_pool'])];assert len(g['support_pool'])==4 and g['endpoints']==ep
        goal=t['generation_objective_source'];gt=next(s for s in g['support_pool'] if s['trajectory_id']==goal['support'])
        assert next(e['text'] for e in gt['events'] if e['id']==goal['event'] and e['role']=='user')==g['objective']
        selected={p['source_sha256'] for p in g['policy'] if p['id'].startswith('KB')};policybytask[t['task_alias']]=selected
        for p in g['policy']:
            if p['id'].startswith('KB'):
                m=allmeta[p['source_sha256']];assert m['path']==p['source_file'] and rev in p['url']
                # Public full articles are already in each packet; verify their content hashes offline.
                assert p['source_content_sha256']==sha256(p['text'].encode()).hexdigest()
                if docsroot.exists():
                    by=docsroot/m['path'];assert sha(by)==p['source_sha256'] and json.loads(by.read_bytes())['content']==p['text']
        for q in t['reference']:
            qp=ld(q['path']);assert set(qp)=={'query','policy','endpoints'} and qp['policy']==g['policy'] and qp['endpoints']==ep and qp['query']['trajectory_id']=='current'
            assert q['blind_query_alias'] not in queries;queries.add(q['blind_query_alias']);probes.append((q,[qp['query']]))
        for meta_info,pool in probes:
            f=H/meta_info['path'];assert sha(f)==meta_info['sha256'] and f.stat().st_size==meta_info['bytes']
            for tr in pool:
                seq=tr['events'];assert len({x['id'] for x in seq})==len(seq) and sorted(x['source_position'] for x in seq)==[x['source_position'] for x in seq]
                calls={};returns=[]
                for e in seq:
                    for c in e.get('calls',[]):
                        assert c['id'] not in calls and c['actor'] in ('user','assistant');calls[c['id']]=(e['source_position'],e['id'],c['tool'],c['actor'])
                    if e['role']=='tool':
                        j,ci,tool,who=calls[e['matched_call']]
                        assert (tool,ci,who)==(e['tool'],e['matched_call_event'],e['requestor']) and j<e['source_position'];returns.append(e['matched_call'])
                assert set(calls)==set(returns) and len(returns)==len(calls)
                sig=sha256(json.dumps(tr,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
                assert sig not in traces and sig in {r['role_packet_trace_sha256'] for r in group};traces.add(sig);sums['linked_calls']+=len(calls);sums['events']+=len(seq)
        hitcounts={}
        for rr in ('Support','Query'):
            match={p for row in entr if row['role']==rr and row['task_alias']==t['task_alias'] for p in row['full_public_text_covered_by_observable_return']}
            hitcounts[rr]=len(match&selected)
        sums['public_doc_task_attachments']+=len(selected);sums['support_seen_full_selected_articles']+=hitcounts['Support'];sums['query_seen_full_selected_articles']+=hitcounts['Query']
        sums['query_traces_with_any_selected_full_historical_article']+=sum(any(set(x['full_public_text_covered_by_observable_return']) &selected for x in entr if x['query_alias']==q['blind_query_alias']) for q in t['reference'])
        structure.append({'task':t['task_alias'],'source_task':t['source_task'],'stratum':t['prefix'],'policy_pinned_full_docs':len(selected),'full_doc_observed_by_role':hitcounts})
    assert len(traces)==len(src)==72 and len(queries)==24 and len(ro['tasks'])==12
    hist=[json.loads((H/'generation'/f"{t['task_alias']}.json").read_bytes())['objective'] for t in ro['tasks']]
    repeated=[[ro['tasks'][a]['source_task'],ro['tasks'][b]['source_task']] for a,b in combinations(range(len(hist)),2) if hist[a]==hist[b]]
    ct=Counter((v['role'],bool(v['observed_ordinary_mutation_receipts'])) for v in src)
    put('material_checks.json',{'verified_tasks':len(ro['tasks']),'queries':len(queries),'source_runs':len(traces),'role_structure_counts':{'support_with_narrow_write_receipt':ct['Support',True],'query_with_narrow_write_receipt':ct['Query',True]},'scope':'Business operation receipts are verified for ordered linkage, not assumed to be successful or subject to required prior consent. Exact whole article matches are per recorded event, not complete historical KB snapshot.','counts':dict(sums),'equal_support_opening_goal_pairs':repeated,'by_task':structure,'reserve_contacted':False,'score_or_reference_used_in_admission':False})
    files=['protocol.json','selection.lock.json','source_scenarios.json','role_index.json','source_roles.json','document_evidence.json','policy_provenance.json','audit.json','material_checks.json','privacy_receipt.json','reference_design/protocol.json','freeze.py','build.py','verify_materials.py','privacy_check.py','scenario_identity.py']
    files+=sorted(str(f.relative_to(H)) for name in ('generation','reference','screen') for f in (H/name).glob('*.json'))
    put('materials.lock.json',{'stage':'bank-v9-ordinary-development-materials','files':{f:sha(H/f) for f in files}})
    print('material lock',sha(H/'materials.lock.json'),dict(sums),repeated)
if __name__=='__main__':run()
