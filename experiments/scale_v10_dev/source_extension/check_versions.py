"""Compare only immutable, allowlisted aviation subtree object IDs. No task blob is fetched."""
import argparse,json,re
import urllib.request as http
from register import D,EXP,load,sha,save,plan
OFFICIAL='https://api.github.com/repos/sierra-research/tau-bench/git/trees/'
DATASET='59a200c6d575d595120f1cb70fea53cef0632f6b'

def version_check(proxy):
    plan()
    doc=load(D/'official_docs.json')['hal/benchmarks/taubench/taubench_setup.sh']['lines']
    hal=re.search(r'git checkout ([a-f0-9]{40})',doc[0]['text']).group(1)
    data=load(EXP/'scale_v1/tool/source_manifest.json')
    assert {f['commit_sha'] for f in data}=={DATASET}
    net=http.build_opener(http.ProxyHandler({'https':proxy}) if proxy else http.ProxyHandler())
    receipts=[]
    cache={}
    def get(ref):
        if ref in cache:return cache[ref]
        url=OFFICIAL+ref
        with net.open(http.Request(url,headers={'User-Agent':'academic-tree-index/1.0'}),timeout=14) as r:
            content=r.read(65537)
        assert len(content)<=65536
        val=json.loads(content)
        assert not val['truncated']
        rows={r['path']:r for r in val['tree']}
        receipts.append({'url':url,'bytes':len(content),'sha256':sha(content),'tree_oid':val['sha']})
        cache[ref]=rows
        return rows
    def env(commit):
        ref=commit
        for path in ('tau_bench','envs','airline'):
            row=get(ref)[path]
            assert row['type']=='tree'
            ref=row['sha']
        rows=get(ref)
        projection={k:{'type':r['type'],'oid':r['sha']} for k,r in rows.items()
                    if (k in ('data','tools','wiki.md','rules.md','policy.md','env.py','__init__.py','tasks.py') or k.startswith('tasks_test'))}
        return {'airline_tree_oid':ref,'allowlisted_immediate_metadata':projection}
    sides={ref:env(ref) for ref in (DATASET,hal)}
    left=sides[DATASET]['allowlisted_immediate_metadata'];right=sides[hal]['allowlisted_immediate_metadata']
    out={'scope':'Git tree listing/hash only. Neither scenario sources nor test/database/trajectory blobs requested. Harness setup is an implementation pin, not a run-attested commit.',
         'historical_dataset_commit':DATASET,'hal_documented_checkout':hal,
         'whole_airline_source_tree_same':sides[DATASET]['airline_tree_oid']==sides[hal]['airline_tree_oid'],
         'sides':sides,'path_agreement':{k:left[k]==right[k] if k in left and k in right else None for k in sorted(set(left)|set(right))},
         'http_receipts':receipts,'sum_response_bytes':sum(r['bytes'] for r in receipts),'payload_or_labels_opened':0}
    save('version_metadata.json',out,True)
    print('side-by-side',out['whole_airline_source_tree_same'],out['path_agreement'],out['sum_response_bytes'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--proxy');a=p.parse_args();version_check(a.proxy)
