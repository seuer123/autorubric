"""Replay the final capacity accounting using only the sealed, nontext projections."""
from pathlib import Path
import hashlib
import json
from collections import Counter
HERE=Path(__file__).resolve().parent
def get(n):return json.loads((HERE/n).read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(n,o):
    p=HERE/n;b=(json.dumps(o,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def main():
    inv=get('inventory.json');ch=get('independent_check.json');strict=get('identity_sensitivity.json')
    refs={(r['domain'],r['task']):r for r in inv['tasks']};ss={(r['domain'],r['new_id']):r for r in strict['rows']}
    out=[]
    for k,r in refs.items():
        if k in ss:
            q=ss[k]
            precise=q['status']=='matched_named_identity_plus_public_signature'
            status='corroborated_reused_scenario_lineage' if precise else 'unique_phrase_matches_to_used_scene_without_strict_identity_corroboration'
        elif r['prior_same_id_group']=='protected_38':status='protected_numeric_id_alias_actual_scenario_unresolved'
        else:status='legacy_id_only_scenario_unresolved'
        out.append({'domain':k[0],'new_id':k[1],'judgment':status,'newly_admissible_independent_scenario':False,'structural_status':r['role_verification']})
    by={}
    for dm in ['airline','retail','both']:
        rows=[r for r in out if dm=='both' or r['domain']==dm];c=Counter(r['judgment'] for r in rows);t=strict['by_domain'][dm]
        by[dm]={'tasks':len(rows),'final_evidence_classes':dict(c),'verified_4S2Q':sum(r['structural_status']=='verified_4S2Q' for r in rows),
            'newly_admissible_independent_scenarios':0,'newly_admissible_families':0,'corroborated_distinct_old_scenarios':t['distinct_corroborated_old_ids'],
            'corroborated_cases_with_verified_roles':t['also_pass_individual_4S2Q'],'corroborated_known_families':len(t['old_families_after_both_checks'])}
    resources=ch['cost_accounting'];air=inv['sources']['airline']['historical_gpt_archive']['bytes']
    known=resources['combined_known_successful_payload_bytes']+strict['additional_successful_public_bytes']
    old_bytes=resources['old_bulk_bytes_including_prior_schema_probe']+strict['old_cache_unique_bytes_scanned_again']+air
    save('conclusions.json',{'summary':by,'cases':out,'global_newly_admissible':0,'priority':'Use these final conservative evidence classes for reporting. The primary results.json uses confirmed_overlap to mean a match under the frozen phrase rule, not complete historical scenario identity.',
         'safeguard':'Every original held record had only task number and previously published family metadata used. Zero original held scenarios/trajectories decoded. 37 new records with protected same number skipped for every scene/object check. Confirmed renumbering makes aliases possible elsewhere in the 127 new source cases screened by machine. Do not claim all 38 semantic equivalents absent or untouched on the new side. Do not admit any for a new test.',
         'costs':{'successful_unique_main_payload_bytes':get('results.json')['resources']['successful_url_payload_bytes'],'verified_simulation_payload_bytes':get('results.json')['resources']['unique_object_bytes'],
             'estimated_total_successful_payload_bytes_across_all_probes':known,'additional_sensitivity_tag_files_bytes':strict['additional_successful_public_bytes'],
             'old_archive_unique_bytes':resources['old_archives_unique_bulk_bytes'],'local_historical_archive_bytes_across_all_scans_and_identity_checks':old_bytes,'no_model_requests':True,'no_scoring':True,'statistical_test_performed':False}})
    files=['README.md','protocol.json','protocol.lock.json','source_commit_correction.lock.json','policy_binding.lock.json','initial_guard.log','private_commit_guard.log',
           'catalog.py','verify.py','policy_evidence.py','identity_sensitivity.py','finish.py','results.json','inventory.json','sources.json','individual_receipts.json','policy_evidence.json','identity_sensitivity.json','independent_check.json','conclusions.json']
    save('delivery.lock.json',{'stage':'Passive two-domain scenario/record census and evidence-graded capacity; frozen originals untouched','files':{f:sha(HERE/f) for f in files}})
    print('verified',by['both'],'payload bytes',known,'lock',sha(HERE/'delivery.lock.json'))
if __name__=='__main__':main()
