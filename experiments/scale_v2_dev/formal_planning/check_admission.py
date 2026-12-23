"""Read a status-only audit manifest; no connection to source logs, labels, model or network."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

BASE=Path(__file__).resolve().parent
DOMAINS=('tool','coding','web')
ROLES=json.loads((BASE/'planning_protocol.json').read_text())['formal_roles']
COMMON={'ordinary_nonsecurity_scope','same_task_and_instance','support_query_disjoint','visible_evidence_integrity',
        'duplicate_and_family_review','reference_procedure_frozen','audit_independent_of_method_outputs'}
EXTRA={'tool':{'policy_environment_version_verified','structured_write_evidence','report_claims_reviewable','independent_blind_semantic_review_prepared'},
       'coding':{'source_revision_verified','upstream_report_locator_verified_without_body','upstream_query_patch_exact_match','function_regression_test_linkage'},
       'web':{'official_template_verified','initial_state_match','reference_trajectory_match','success_and_side_effect_reference_provenance'}}
ALLOWED={'domain','id','structural_status','checks','support_trace_hashes','query_trace_hashes','audit_sha256','reason_code'}
REASONS={'out_of_scope','source_unavailable','state_uncertain','unusable_reference','duplicate','family_contamination','insufficient_independent_traces','pending_review'}


def valid_hash(s):
    return isinstance(s,str) and bool(re.fullmatch(r'[0-9a-f]{64}',s))


def build_status(evidence):
    records={}
    for r in evidence:
        if set(r)-ALLOWED or r['domain'] not in DOMAINS:
            raise ValueError('Unexpected field, outcome, or domain in status-only audit record')
        key=r['domain'],r['id']
        if key in records:
            raise ValueError('Duplicate admission record')
        records[key]=r
    out={}
    for domain in DOMAINS:
        ladder=json.loads((BASE/(domain+'_candidate_ladder.json')).read_text())['rows']
        status=[]
        for candidate in ladder:
            key=domain,candidate['id']
            r=records.pop(key,None)
            if not r:
                stat,reason='pending','pending_review'
            else:
                stat=r['structural_status'];reason=r.get('reason_code')
                if stat not in {'pass','exclude','pending'} or not valid_hash(r.get('audit_sha256')):
                    raise ValueError('Each supplied status requires admissible status and auditable SHA-256')
                if stat=='pass':
                    checks=r['checks'];s=r['support_trace_hashes'];q=r['query_trace_hashes']
                    if set(checks)!=(COMMON|EXTRA[domain]) or any(v is not True for v in checks.values()):
                        raise ValueError('Missing or unsupported check in '+str(key))
                    if not (isinstance(s,list) and isinstance(q,list) and len(s)==ROLES[domain]['support'] and len(q)==ROLES[domain]['query'] and
                            all(valid_hash(x) for x in s+q) and len(set(s+q))==len(s)+len(q)):
                        raise ValueError('Need the registered distinct Support and Query hashes for '+domain)
                    reason=None
                elif reason not in REASONS:
                    raise ValueError('Missing or non-structural exclusion reason')
            status.append(dict(rank=candidate['rank'],id=candidate['id'],family=candidate['family'],status=stat,reason=reason))
        out[domain]={}
        for m in (10,20,30):
            prefix=status[:m];ok=[r for r in prefix if r['status']=='pass']
            out[domain][str(m)]={'planned':m,'passed':len(ok),'pending':sum(r['status']=='pending' for r in prefix),
                                 'excluded':sum(r['status']=='exclude' for r in prefix),'accepted_groups_or_proxies':len({r['family'] for r in ok})}
        out[domain]['all_audited_in_rank_order']=[r for r in status if r['status']!='pending']
    if records:
        raise ValueError('Submitted status for out-of-pool ID')
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--evidence',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args()
    data=json.loads(a.evidence.read_text()) if a.evidence else {'rows':[]}
    output={'scope':'Technical readiness only. Claims of receipt of each source must be backed by the independent audit files referenced in the manifest; this checker validates status and counts, not underlying semantics.','input_manifest_sha256':hashlib.sha256(a.evidence.read_bytes()).hexdigest() if a.evidence else None,'status':build_status(data['rows'])}
    text=json.dumps(output,indent=2,ensure_ascii=False)+'\n'
    if a.output:a.output.write_text(text)
    else: print(text,end='')
