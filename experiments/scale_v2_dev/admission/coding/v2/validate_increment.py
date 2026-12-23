"""Offline integrity checks for ranks 11-30 plus the previously sealed ten."""
import hashlib
import json
from pathlib import Path
from audit_increment import HERE,V2,counts,read,sha

def verify():
    summary=read(HERE/'summary.json')
    for name,expected in summary['original_10_file_sha256'].items():assert sha(HERE.parent/name)==expected
    header=read(HERE/'incremental_case_audit.json');new=header['rows']
    original=read(HERE.parent/'case_audit.json')['rows'];all_rows=original+new
    ladder=read(V2/'formal_planning/coding_candidate_ladder.json')['rows'][:30]
    assert [(r['task_id'],r['rank']) for r in all_rows]==[(r['id'],r['rank']) for r in ladder]
    manifest=read(HERE/'cumulative_admission_evidence.json')['rows']
    assert len(manifest)==30 and len({r['id'] for r in manifest})==30
    for r,e in zip(all_rows,manifest):
        expected=hashlib.sha256((json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()).hexdigest()
        assert e['id']==r['task_id'] and e['audit_sha256']==expected and e['structural_status']!='pass'
        if r['technical_status']!='structural_pass':continue
        ids=r['usable_support_ids']+r['usable_query_ids']
        selected=[x for x in r['records'] if x['record'] in ids]
        assert len(r['usable_support_ids'])==4 and len(r['usable_query_ids'])==2
        for name in ['source_run','behavior_sha256','native_sha256','visible_sha256']:
            assert len({x[name] for x in selected})==6
        for x in selected:
            if x['role']=='query':
                refs=x['sealed_upstream'];assert refs['report_body_read'] is False and refs['report_head_http_status']==200 and refs['published_patch_sha256']==x['patch_sha256']
    assert summary['additional_body_bytes']==sum(r.get('transfer_bytes',0) for r in new)<=100*1024*1024
    assert summary['ranks_1_30_reusing_previous_10']==counts(all_rows) and summary['ranks_11_30']==counts(new)
    print('Verified original hashes, frozen order, independent role fingerprints, sealed exact reference locators, transfer cap, 20 incremental/30 cumulative denominators.')
if __name__=='__main__':verify()
