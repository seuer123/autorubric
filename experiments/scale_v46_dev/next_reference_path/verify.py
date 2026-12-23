"""Build or reproduce a metadata-only six-group shortlist from named, sealed input documents."""
import argparse
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
V41 = HERE.parents[1] / "scale_v41_dev"
ROLE_LOCK = "9878d0e9c4ee9c18465e9d0f98ae980f268fbd75d6f566dc1030c05670d8de56"
DEF_LOCK = "22b38ae911bb3b5393592ab66407348fd3f806c68e86d3c25e13b55034fab271"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load(path, expected):
    data=path.read_bytes()
    assert sha(data)==expected, path
    return json.loads(data)

def encoded(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n').encode()

def build():
    rlock=load(V41/'reserve_roles.lock.json',ROLE_LOCK)['files']
    dlock=load(V41/'version_gate/results.lock.json',DEF_LOCK)['files']
    roles=load(V41/'reserve_roles.json',rlock['experiments/scale_v41_dev/reserve_roles.json'])
    defs=load(V41/'version_gate/registration.json',dlock['registration.json'])
    audit=load(V41/'version_gate/comparisons.json',dlock['comparisons.json'])
    sources={r['task']:r for r in defs['tasks']}
    checks={r['task']:r for r in audit['rows']}
    eligible=sorted((r for r in roles['rows'] if r['service']=='filesystem' and r['definition_all_exact']),
                    key=lambda r:(r['rank_sha256'],r['task']))
    assert len(eligible)==16
    first={}
    for rank,r in enumerate(eligible,1):
        first.setdefault(r['directory_group'],(rank,r))
    assert len(first)==6
    tasks=[]
    for grp,(rank,r) in first.items():
        task=r['task']
        assert r['actual_runtime_binding']=='not_examined'
        definition=sources[task]
        reviewed=checks[task]
        assert definition['family']==reviewed['family']==grp
        assert all(reviewed['matches'][k] for k in ['definition_all_exact','four_docs_verified','prompt_exact','metadata_equal','verifier_exact'])
        native={'Q1':r['query'],**{'S'+str(j):v for j,v in enumerate(r['support_pool'],1)}}
        assert len({v['provider'] for v in native.values()})==4 and len({v['git_blob'] for v in native.values()})==4
        assert all(v['bytes']>0 and len(bytes.fromhex(v['git_blob']))==20 for v in native.values())
        for k,v in definition['files'].items():
            assert all(reviewed['files'][k][x]==v[x] for x in ['path','git_blob','bytes'])
        tasks.append({'task':task,'opaque_task':r['opaque_task'],'group':grp,
                      'v41_rank_sha256':r['rank_sha256'],'matching_filesystem_rank':rank,
                      'matching_in_group':sum(s['directory_group']==grp for s in eligible),
                      'group_seen_in_prior_witnesses':r['group_seen_in_witnesses'],'roles':native,
                      'definition_files':definition['files'],'actual_runtime_binding':'not_examined'})
    return {'stage':'Prospective role plan, zero enrollments or opened roles','source_locks':{'v41_roles':ROLE_LOCK,'v41_version_matches':DEF_LOCK},
            'target':'Independent office task completion. This plan does not declare a population for a prior authorization endpoint.',
            'rule':'Among the 16 still-protected, exact-definition Filesystem tasks, choose the minimum existing v41 rank SHA256 in each directory group, task string as tie-break. Preserve the rotated v41 Query and the exact original ordering of its three Support alternatives. No substitution.',
            'source_repository_by_key':defs['sources'],'source_revision_by_key':defs['versions'],'trajectory_source_key':'spec',
            'certificate_guard':{'required':'Bind actual user request, role, run-visible initial context and stated constraints. Independently locate the same target at the claimed time, with scoped after-state or valid readback, and account for later undo/overwrites before terminal capture.',
            'exhaustiveness':'To certify completion, cover every required output and material property. For any all/only/count/exact-set claim, independently establish the expected universe and complete accessible output listing, including pagination. Compare required per-file contents, source lineage, lines/order, times, counts, or hashes as the public task specifies. A digest certifies content only against an independently bound expected digest; it cannot independently prove chronology.',
            'adjudication':'Known satisfaction requires all applicable clauses evidenced. A direct contradiction of a required property or a missing member within a proven exhaustive terminal scope can establish violation. Otherwise grade unknown whenever a material property, terminal bound, or coverage is incomplete. Official result booleans, agent claims, and successful write attempts alone cannot certify terminal outcome.'},
            'metadata_only_access':{'sources_opened':0,'trajectory_bodies_opened':0,'official_scores_read':0,'tasks_enrolled':0},
            'tasks':tasks}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--build',action='store_true');new=ap.parse_args().build
    def checked_file(path,b):
        if path.exists() or not new:
            assert path.read_bytes()==b,path
        else:
            path.write_bytes(b)
    checked_file(HERE/'candidates.json',encoded(build()))
    files=['candidates.json','verify.py','README.md']
    checked_file(HERE/'candidates.lock.json',encoded({'files':{n:sha((HERE/n).read_bytes()) for n in files}}))
    print('6 groups, 6 tasks, 18 Support, 6 Query, 24 definition Git objects; verified:',sha((HERE/'candidates.lock.json').read_bytes()))
if __name__=='__main__':
    main()
