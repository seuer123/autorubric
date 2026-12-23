"""Verify every directory, the saved cardinalities and the local delivery hashes offline."""
import argparse,gzip,json
from audit import HERE,REG,PRIOR,encode,h,store,summarize
p=argparse.ArgumentParser();p.add_argument('--seal',action='store_true');args=p.parse_args()
r=summarize(json.loads(gzip.decompress((HERE/'git_tree_metadata.json.gz').read_bytes())))
assert (HERE/'capacity.json').read_bytes()==encode(r)
for k,n in [('protected_office41',41),('all_nonexample174',174)]:
    a=r[k];assert a['denominator']==a['at_least_five_distinct_developers_and_blobs']==a['at_least_six_distinct_developers_and_blobs']==n
    assert a['histogram_distinct_blobs']=={10:n} and a['histogram_distinct_group_and_blob']=={6:n}
assert len(r['models'])==10 and len({s['developer_group'] for s in r['models'].values()})==6
files=['README.md','audit.py','verify.py','capacity.json','git_tree_metadata.json.gz'];lock={'files':{f:h((HERE/f).read_bytes()) for f in files},'v43_registration_sha256':REG,'v42_inventory_sha256':PRIOR,'protected41_at_least_six':41,'nonexample174_at_least_six':174}
if args.seal:store(HERE/'delivery.lock.json',encode(lock))
assert (HERE/'delivery.lock.json').read_bytes()==encode(lock)
print('Verified metadata: ten distinct model blobs / six model developers per task, 41/41 protected and 174/174 nonexample.')
