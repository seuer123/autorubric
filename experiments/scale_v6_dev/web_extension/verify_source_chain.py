"""Verify the original downloaded-object checks through pinned remote metadata and immutable receipts."""
from obtain import *
def main():
    verify('inventory.lock.json');verify('eligibility.lock.json')
    source=load(HERE/'inventory.json')
    objects={(r['task'],r['role']):r for r in source['roles']}
    checks=[]
    for p in sorted((HERE/'source_receipts').glob('*.json')):
        r=load(p);obj=objects[r['task'],r['role']]
        for name in ('task','rank','model','path','role','bytes','revision','blob','exp_name'):assert obj[name]==r[name]
        assert r['revision']==sc.REV and re.fullmatch(r'(?:[a-f0-9]{40}|[a-f0-9]{64})',r['blob'])
        assert re.fullmatch(r'[a-f0-9]{64}',r['raw_sha256']) and sha(HERE/'visible'/r['task']/(r['role']+'.json'))==r['visible_sha256']
        runs=[load(t)for t in (HERE/'transfer_attempts').glob(r['task']+'_'+r['role']+'_*.json')]
        if r['source_mode']=='pinned_remote':assert exactly_one(runs,r['bytes']) and r['acquired_bytes']==r['bytes']
        else:assert not runs and r['acquired_bytes']==0
        if len(r['blob'])==64:assert r['raw_sha256']==r['blob']
        checks.append((r['task'],r['role']))
    assert len(checks)==len(set(checks))==40
    wire=sum(load(p)['charged_bytes']for p in (HERE/'transfer_attempts').glob('*.json'))
    a=load(HERE/'acquisition.json');assert wire+a['metadata_bytes']==a['archive_and_metadata_charged_bytes']<=CAP
    save(HERE/'source_chain_check.json',{'verified_bound_projected_files':len(checks),'archive_bytes':wire,'configuration_bytes_including_retry':a['metadata_bytes'],'source_total':a['archive_and_metadata_charged_bytes'],'pinned_revision':sc.REV,'external_annotation_values_read':0,'scope':'The transfer checked the raw body against the remote git-blob SHA1 or SHA256 before discarding media; this offline recheck validates the locked identity and size chain and retained projection SHA256. It cannot recompute raw body content without re-fetching.'})
def exactly_one(rows,size):return len([x for x in rows if x['status']=='complete'and x['charged_bytes']==size])==1 and len(rows)<=2
if __name__=='__main__':main()
