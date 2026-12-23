"""Verify both passes and report role denominators for complete groups, separately from all observed projections."""
import hashlib
import json
from pathlib import Path
from audit_increment import HERE,counts,read,sha
from validate_increment import verify

def check():
    verify()
    original=read(HERE.parent/'case_audit.json')['rows'];new=read(HERE/'incremental_final_cases.json')['rows']
    summary=read(HERE/'final_summary.json');diagnosis=read(HERE/'projection_followup.json')
    assert sha(HERE/'projection_followup.json')==summary['followup_sha256']
    assert summary['additional_bytes_all_checks']==read(HERE/'summary.json')['additional_body_bytes']+diagnosis['bytes']<=100*1024*1024
    assert summary['ranks_11_30']==counts(new) and summary['ranks_1_30_reusing_previous_10']==counts(original+new)
    evidence=read(HERE/'cumulative_final_admission_evidence.json')['rows']
    for c,e in zip(original+new,evidence):
        assert c['task_id']==e['id']
        h=hashlib.sha256((json.dumps(c,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()).hexdigest();assert h==e['audit_sha256']
    first=read(HERE/'incremental_case_audit.json')['rows']
    for i,j in zip(first,new):
        if i['technical_status']==j['technical_status']:continue
        f=j['followup_evidence']
        assert f in diagnosis['records'] and i['technical_status']=='pending_evidence' and j['technical_status']=='excluded'
        assert f['unhandled_shapes_count']==0 and f['assistant_action_count']==f['tool_observation_count']==0
    out={}
    for name,rows in [('new_20',new),('cumulative_30',original+new)]:
        okay=[r for r in rows if r['technical_status']=='structural_pass']
        q=[x for r in okay for x in r['records'] if x['record'] in r['usable_query_ids']]
        assert all(x['sealed_upstream']['report_head_http_status']==200 and x['sealed_upstream']['matches_query_patch_by_sha256'] for x in q)
        out[name]={'planned':len(rows),'complete_groups':len(okay),'complete_group_support':4*len(okay),
                   'complete_group_query':len(q),'exact_patch_and_report_locator':len(q),'same_query_patch_in_own_pool':sum(bool(x.get('same_patch_as_support')) for x in q)}
    p=HERE/'complete_group_counts.json';p.write_text(json.dumps(out,indent=2)+'\n')
    print(out)
if __name__=='__main__':check()
