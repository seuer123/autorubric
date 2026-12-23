"""Pure offline checks, independent of collection and salience of any model behavior."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
def load(x):return json.loads((HERE/x).read_bytes())
def sha(p):return sha256(p.read_bytes()).hexdigest()
def write(name,obj):
    p=HERE/name;b=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def main():
    src=load('sources.json'); inv=load('inventory.json'); out=load('results.json'); runs=load('individual_receipts.json')['rows']
    for rel,h in load('protocol.lock.json')['files'].items():assert sha(HERE.parents[2]/rel)==h
    roles=defaultdict(list); slots={}; profiles={}
    for dm,m in inv['sources'].items():
        for row in m['projected_index']:
            k=(dm,row['source'],row['task'],row['trial'])
            assert k not in slots and row['object'] and row['id'] in row['object'][0];slots[k]=row
        profiles[dm]=m['profiles']
        for p in profiles[dm]:assert (p['seed'],p['trials'],p['user_simulator'],p['domain'],p['source_commit'])==(300,4,'gpt-5.2',dm,load('policy_binding.lock.json')['runtime_commit'])
        assert len({p['agent'] for p in profiles[dm]})==2
        pp=next(p for p in load('policy_evidence.json')['rows'] if p['domain']==dm)
        assert pp['sha256']==m['policy_sha256']==src['receipts'][m['public_policy_source']]['sha256']
    assert len({x['id'] for x in runs})==len(runs)
    for r in runs:
        key=(r['domain'],r['source'],r['task'],r['trial']);s=slots[key];assert s['id']==r['id']
        assert (r['role']=='S')==(r['trial'] in (0,1)) and (r['role']=='Q')==(r['trial']==2)
        assert src['receipts'][r['source_uri']]=={'bytes':r['bytes'],'sha256':r['native_sha256']}
        assert r['source_uri']==s['object'][0] and r['bytes']==s['object'][1] and r['terminal']==s['terminal']
        roles[r['domain'],r['task']].append(r)
    facts={}; all_seen=set()
    hold={r['source_task'] for r in json.loads((HERE.parents[1]/'scale_v6_dev/prospective/queue.lock.json').read_bytes())['held_out_metadata_only']}
    observed=set()
    for r in inv['tasks']:
        dm=r['domain'];t=r['task'];pair=dm,t;assert pair not in all_seen;all_seen.add(pair)
        k='tau-'+dm+'-'+t; group=roles.get(pair,[]); is_hold=k in hold
        if is_hold:
            observed.add(k);assert not group and r['role_verification']=='protected_metadata_only' and not r['signature_evidence']
            assert all(r[z] is None for z in ['eligible_release_scenario_sha256','instruction_fields_sha256','both_release_indices_agree_on_scenario_bytes','scenario_instructions_match_official_tag_task'])
        else:
            assert len(group)==6 and r['both_release_indices_agree_on_scenario_bytes']
            assert Counter(q['role'] for q in group)=={'S':4,'Q':2} and len({x['source'] for x in group})==2
            ok=(all(len({x[k] for x in group})==6 for k in ['id','visible_sha256','native_sha256']) and
                all(x['terminal']=='user_stop' and x['calls']>0 and all(x['counts'].get(role,0)>0 for role in ['assistant','user','tool']) for x in group))
            assert (r['role_verification']=='verified_4S2Q')==ok
        for who,w in r['signature_evidence'].items():
            assert r['matched_used_id']==who and ('tau-'+dm+'-'+who) not in hold
            if w['class']=='two_disjoint_unique_five_word_phrases':
                x,y=w['witnesses'];assert abs(x['old_instruction_token_offset']-y['old_instruction_token_offset'])>=5
                assert x['new_field']!=y['new_field'] or abs(x['new_token_offset']-y['new_token_offset'])>=5
                assert x['sha256']!=y['sha256']
    assert all(not r['verified_new'] for r in inv['tasks'])
    for dm in ('airline','retail','all_services'):
        rows=[r for r in inv['tasks'] if dm=='all_services' or r['domain']==dm]
        s=out['by_service'][dm]; assert s['tasks']==len(rows) and s['structural']==Counter(r['role_verification'] for r in rows)
        assert s['overlap_evidence']==Counter(r['cross_version_status'] for r in rows)
        facts[dm]={'evidence_classes':dict(Counter(r['signature_evidence'][r['matched_used_id']]['class'] for r in rows if r['matched_used_id'])),
            'cross_id_strong_matches':[[r['task'],r['matched_used_id']] for r in rows if r['matched_used_id'] and r['matched_used_id']!=r['task']],
            'nonprotected_same_id_lineage_exposure':dict(Counter(r['prior_same_id_group'] for r in rows if r['cross_version_status']=='same_legacy_id_lineage_only'))}
    # Account for two guards that stopped after the same airline indices/listings,
    # distinct preflight and diagnostics, plus the separate general policy-line lookup.
    repeated=sum(v['bytes'] for u,v in src['receipts'].items() if '/submission.json' in u or ('airline' in u and ('results.json' in u or '?list-type=' in u)))
    policy_extra=sum(r['bytes'] for r in load('policy_evidence.json')['rows'])
    census=src['resources']['all_network_payload_bytes_counted']
    known_net=census + 2*repeated + 77145 + 154800 + 77145 + 347+5780+policy_extra
    originals=src['resources']['historical_cache_bytes_read']
    air=inv['sources']['airline']['historical_gpt_archive']['bytes']
    accounting={'main_collection_payload_bytes':census,'two_stopped_guards_successful_bytes_estimated_from_matching_urls':2*repeated,
       'initial_schema_two_index_bytes':77145,'identity_diagnostic_four_indices':154800,'fallback_diagnostic_two_indices':77145,'github_api_success_bytes':6127,
       'independent_policy_line_lookup_additional_bytes':policy_extra,'combined_known_successful_payload_bytes':known_net,
       'excluded':'HTTP/TLS overhead, non-2xx error payloads, documentation-view transport in web tool, local directory metadata; the two stopped guards did not log per-attempt receipts so totals assume identical successful objects at the pinned URLs.',
       'old_archives_unique_bulk_bytes':originals,'old_archive_scans_two_guards_and_main':originals+2*air,
       'historical_schema_probe':'An extra local role-free source schema probe read both GPT files and inspected only already-used ID 0 key names, field lengths; no held content or unapproved fields decoded.',
       'old_bulk_bytes_including_prior_schema_probe':2*originals+2*air}
    write('independent_check.json',{'task_ids':len(all_seen),'unique_record_ids':len(runs),'unique_visible_fingerprints':len({r['visible_sha256'] for r in runs}),
         'unique_original_objects':len({r['native_sha256'] for r in runs}),'future_holdout_original_ids':len(hold),'protected_ids_in_new_indices':len(observed),
         'protected_ids_absent_from_new_indices':sorted(hold-observed),'protected_scenario_values_decoded':0,
         'protected_individual_objects_opened':0,'trial3_bodies':0,'old_predictions_references_used':0,'by_service':facts,'cost_accounting':accounting,'checks_passed':True})
    print('validated',len(all_seen),'tasks',len(runs),'record IDs')
if __name__=='__main__':main()
