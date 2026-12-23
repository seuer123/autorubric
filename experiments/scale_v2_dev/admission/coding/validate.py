"""Recheck the retained structural evidence without opening a source trajectory or a label."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
def row_hash(r):
    return hashlib.sha256((json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':'))+'\n').encode()).hexdigest()

def main():
    cases=read(ROOT/'case_audit.json')['rows'];evidence=read(ROOT/'admission_evidence.json')['rows'];s=read(ROOT/'summary.json')
    ladder=read(ROOT.parents[1]/'formal_planning/coding_candidate_ladder.json')['rows'][:10]
    assert [r['task_id'] for r in cases]==[r['id'] for r in ladder]==[r['id'] for r in evidence]
    assert len(cases)==10 and s['bytes_read']<=157286400 and s['formal_report_bodies_read']==0
    for c,e in zip(cases,evidence):
        assert row_hash(c)==e['audit_sha256'] and e['structural_status']!='pass'
        if c['technical_status']=='structural_pass':
            ids=set(c['usable_support_ids']+c['usable_query_ids']);r=[x for x in c['records'] if x['record'] in ids]
            assert len(ids)==len(r)==len({x['behavior_sha256'] for x in r})==len({x['visible_sha256'] for x in r})==len({x['source_run'] for x in r})==6
            assert len(c['usable_support_ids'])==4 and len(c['usable_query_ids'])==2
            for q in r:
                if q['role']=='query':
                    ss=q['sealed_upstream']
                    assert ss['report_head_http_status']==200 and ss['report_body_read'] is False
                    assert q['patch_sha256']==ss['published_patch_sha256']
    print('10 fixed cases; stored run hashes, closed result endpoints, cross-role separation, byte cap and admission state checks passed.')
if __name__=='__main__':main()
