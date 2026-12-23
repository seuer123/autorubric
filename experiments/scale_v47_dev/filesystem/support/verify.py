"""Check immutable role membership, released integer event addresses, totals and scope offline."""
import argparse,json,re
from collections import Counter
from structure import HERE,BASE,SCANNER,READ,WRITE,digest,pretty,store
from driver import REG,SLOTS,bound

def main():
    tasks,mhash=bound(REG);allowed={t['task']:t for t in tasks};b=(HERE/'manifest.json').read_bytes();m=json.loads(b);assert m['registration_sha256']==REG and mhash==m['registration_json_sha256'] and m['pinned_scanner_sha256']==SCANNER;rows=m['rows'];assert len(rows)==len({(r['task'],r['slot']) for r in rows})==18;files=[];valid=[]
    for r in rows:
        t=allowed[r['task']];s=r['slot'];assert s in SLOTS and t['opaque_task']==r['opaque_task'] and r['source_git_blob']==t['roles'][s]['git_blob'] and r['source_bytes']==t['roles'][s]['bytes'] and r['prompt_git_blob']==t['prompt']['git_blob']
        if r['status']=='failed':assert r['stage'] and r['reason'];continue
        p=BASE/r['bindings'];raw=p.read_bytes();assert p.resolve().is_relative_to(HERE) and digest(raw)==r['bindings_sha256'];e=json.loads(raw)['events'];assert all(re.fullmatch('m[0-9]+',k) for k in e)
        counts=Counter(x['type'] for x in e.values());assert counts['call']==r['native_calls'] and counts['receipt']==r['linked_native_receipts'];assert r['source_bytes_verified']==r['source_bytes'];assert all(x.get('operation','') in (READ|WRITE|{'other_native_operation',''}) for x in e.values())
        linked=[]
        for k,v in e.items():
            if v['type']=='receipt':
                assert set(v)=={'type','for','operation','category','mcp_error_flag','native_error','nonempty_observation'};ref=v['for'];assert ref in e and e[ref]['type']=='call' and int(ref[1:])<int(k[1:]) and e[ref]['operation']==v['operation'];linked.append(ref)
            elif v['type']=='public_assistant_message':assert set(v)=={'type','length_utf8'}
            else:assert set(v)=={'type','operation','category'}
        assert len(linked)==len(set(linked));assert {i for i,v in e.items() if v['type']=='call'}-set(linked)==set(r['unpaired_call_addresses']);assert sum(v.get('nonempty_observation') is True for v in e.values())==r['nonempty_linked_receipts'];assert sum(v.get('native_error') is True for v in e.values())==r['error_receipts']
        assert (r['status']=='ok')==bool(r['public_prompt_prefix_match']);files.append(p);valid.append(r)
    groups=m['tasks'];assert len(groups)==6 and all(len([r for r in rows if r['task']==t])==3 for t in groups)
    stats={'registered_tasks':6,'registered_support_roles':18,'verified_support_roles':len(valid),'public_prompt_bound_roles':sum(r['public_prompt_prefix_match'] for r in valid),'all_traces_same_full_user_text_tasks':sum(v['all_roles_identical_complete_user_text'] for v in groups.values()),'source_prompt_bytes':sum(v['verified_prompt_bytes'] for v in groups.values()),'source_support_bytes':sum(v['verified_support_bytes'] for v in groups.values()),'source_total_bytes':m['source_cost_successful_bytes'],'native_calls':sum(r['native_calls'] for r in valid),'unique_receipts':sum(r['linked_native_receipts'] for r in valid),'nonempty_receipts':sum(r['nonempty_linked_receipts'] for r in valid),'receipts_with_error_flag_or_error_shape':sum(r['error_receipts'] for r in valid),'last_public_assistant_by_role':sum(r['last_public_assistant_present'] for r in valid),'all_three_distinct_operation_sequences_tasks':sum(v['distinct_ordered_operation_shapes']==3 for v in groups.values()),'all_three_distinct_argument_and_receipt_sequences_tasks':sum(v['distinct_ordered_data_bearing_executions']==3 for v in groups.values()),'query_or_evaluation_bodies':0,'model_calls':0}
    assert stats['source_prompt_bytes']+stats['source_support_bytes']==stats['source_total_bytes'];return stats,files
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--seal',action='store_true');a=ap.parse_args();s,files=main();fixed=[HERE/n for n in ['driver.py','structure.py','verify.py','README.md','manifest.json']];out={'registration_sha256':REG,'pinned_v41_scanner_sha256':SCANNER,'files':{str(f.relative_to(HERE)):digest(f.read_bytes()) for f in fixed+files},'counts':s}
    if a.seal:store(HERE/'delivery.lock.json',pretty(out))
    assert (HERE/'delivery.lock.json').read_bytes()==pretty(out);print(s)
