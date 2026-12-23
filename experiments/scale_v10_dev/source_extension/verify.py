"""Reconstruct findings from local receipts and four cached raw ZIP directory slices."""
import struct,sys
from collections import Counter
from register import D,PICKS,HF_REV,load,save,sha,plan
from collect import central,BUDGET

def verify(create):
    p=plan()
    catalog=load(D/'catalog.json');received=load(D/'download_receipts.json')
    zips=load(D/'archive_checks.json');docs=load(D/'official_docs.json');versions=load(D/'version_metadata.json')
    assert catalog['dataset_revision']==HF_REV and catalog['index_exhaustion_verified_against_dataset_siblings']
    assert catalog['airline']==47 and catalog['retail']==0 and len(catalog['airline_retail_entries'])==47
    assert all(x['path'].startswith('taubench_airline_') for x in catalog['airline_retail_entries'])
    assert catalog['gated'] is False and catalog['private'] is False and not catalog['license_fields'] and not catalog['license_or_readme_paths']
    archives={r['path']:r for r in catalog['airline_retail_entries']}
    assert set(zips)==set(PICKS)
    total=0
    ranges=[r for r in received['requests'] if 'requested_range' in r]
    assert sum(r['read_bytes'] for r in received['requests'])==received['bounded_collection_response_body_bytes']
    for name,row in zips.items():
        label='gemini' if 'gemini' in name else 'gpt'
        end=(D/'directory_bytes'/f'{label}-eocd.bin').read_bytes()
        directory=(D/'directory_bytes'/f'{label}-central.bin').read_bytes()
        sig,d1,d2,here,count,siz,offset,c=struct.unpack('<4s4H2LH',end)
        assert sig==b'PK\x05\x06' and d1==d2==c==0 and here==count==1 and siz==len(directory)
        assert len(end)==22 and offset+len(directory)+len(end)==archives[name]['size']
        assert row['remote_archive_sha256_from_lfs']==archives[name]['lfs']['oid']
        assert central(directory)==row['entries'] and row['entries'][0]['suffixes']=='.json'
        assert row['member_body_bytes_requested']==0 and not row['entries'][0]['encrypted_general_purpose_bit']
        for a,b,blob in [(offset,offset+siz-1,directory),(offset+siz,offset+siz+21,end)]:
            req=[r for r in ranges if '/'+name+'?' in r['url'] and r['requested_range']==f'bytes={a}-{b}']
            assert len(req)==1 and req[0]['http']==206 and req[0]['sha256']==sha(blob)
            total+=len(blob)
    assert len(ranges)==4 and total==307
    assert any('encryption of agent traces before uploading' in line['text'] for line in docs['README.md']['lines'])
    assert versions['whole_airline_source_tree_same'] and all(versions['path_agreement'].values())
    assert versions['sides'][versions['historical_dataset_commit']]==versions['sides'][versions['hal_documented_checkout']]
    assert 'tasks_test.py' in versions['path_agreement'] and 'tools' in versions['path_agreement']
    budget=received['overall_conservative_upper_bound_bytes']+versions['sum_response_bytes']
    assert budget<BUDGET
    tasks=Counter(t.split('-')[1] for t in p['eligible_old_task_ids'])
    result={'old_tasks':dict(tasks),'eligible_old_tasks':len(p['eligible_old_task_ids']),'named_hal_archives':{'airline':47,'retail':0},
            'archives_sampled':len(zips),'distinct_provider_names_in_samples':2,'individual_query_or_member_bodies_read':0,
            'new_supports_accepted':0,'domain_definition_evidence':'identical airline source-tree OIDs at documented checkout and historical archive revision',
            'live_run_version_and_allowed_instance_binding':'unknown; no archive-level run metadata decoded',
            'logged_request_response_and_terminal_state':'unverified','source_independence_and_deduplication':'unverified',
            'initial_sampling_basis':'same taubench toolcalling family, two named providers; even public ZIP directory is not a task-level search index',
            'zip_directory_bytes_received':total,'zip_body_bytes_excluding_directory':0,'overall_conservative_body_byte_upper_bound':budget,
            'max_body_bytes':BUDGET,'network_in_verify':False,'model_calls':0}
    save('acceptance.json',result,create)
    files=[r for r in D.iterdir() if r.is_file() and r.name!='delivery.lock.json']+list((D/'directory_bytes').iterdir())
    save('delivery.lock.json',{'stage':'HAL directory-level source extension admission; no new material',
         'sha256':{str(f.relative_to(D)):sha(f.read_bytes()) for f in sorted(files)}},create)
    print('Verified 47+18 prior tasks, 47 airline archives, 2 directory-only samples, 0 admissions.',sha((D/'delivery.lock.json').read_bytes()))
if __name__=='__main__':verify('--create' in sys.argv)
