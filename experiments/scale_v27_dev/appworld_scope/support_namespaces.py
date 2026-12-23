"""Select URL's first path component only; never parse request parameters or open a held-out run."""
from concurrent.futures import ThreadPoolExecutor
import json,re
from public_fields import HERE, PRIOR, plan,seal,constants,get,central,D
from explorer import field_offsets,space
BUSINESS={'gmail','phone','simple_note','spotify','splitwise','todoist','venmo','file_system','amazon'}
HELPERS={'admin','api_docs','supervisor'}
PATH_PREFIX=re.compile(rb'"(?:\\?/)([a-z][a-z_0-9]*)(?=\\?/|[?"])')
def classify(line):
    fields,end=field_offsets(line,space(line,0));assert not line[end:].strip()
    if 'url' not in fields:return 'unknown'
    a,b=fields['url']
    # Extract only the first namespace from this specific top-level URL. The remaining path is never deserialized.
    m=PATH_PREFIX.match(line,a,b)
    if not m:return 'unknown'
    ns=m[1].decode('ascii')
    if ns=='amazon' or ns in HELPERS:return ns
    return 'other_business' if ns in BUSINESS else 'unknown'
def run():
    assert (HERE/'public_fields.json').is_file() and (HERE/'explorer_fields.json').is_file()
    design=plan();sources=json.loads((PRIOR/'appworld_metadata.json').read_bytes())['archives'];role=design['role_allocation_for_index_probe_only'];ids=set(design['representative_variant'].values())
    use=[a for a in sources if a['model'] in role['Support']]
    assert len(use)==3 and all(a['model']!=role['Query_DO_NOT_OPEN'] for a in use)
    k=constants()
    def process(src):
        blob=get(src['immutable_bundle_url'],5500000)
        assert D(blob)==src['bundle_sha256']
        rows={}
        with central(blob,k) as z:
            for info in z.infolist():
                m=re.search(r'(?:^|/)([a-f0-9]{7}_\d+)/logs/api_calls\.jsonl$',info.filename)
                if not m or m[1] not in ids:continue
                assert info.file_size<=1<<20
                assert m[1] not in rows
                with z.open(info) as f:
                    kinds=set()
                    for line in f:
                        if line.strip():kinds.add(classify(line))
                rows[m[1]]={'business_amazon_observed':'amazon' in kinds,'other_business_observed':'other_business' in kinds,
                            'unknown_namespace_observed':'unknown' in kinds,'helper_observed':bool(kinds&HELPERS),'nonempty':bool(kinds)}
        assert set(rows)==ids
        return src['model'],dict(bundle_sha256=D(blob),by_task=rows)
    with ThreadPoolExecutor(max_workers=3) as ex:models=dict(ex.map(process,use))
    x=json.loads((HERE/'public_fields.json').read_bytes())['projection']
    evidence={}
    for t in design['representative_variant'].values():
        cells=[m['by_task'][t] for m in models.values()]
        evidence[t]={'required_business_app_count':x[t]['allowed_scalar_values']['num_apps'],
                     'supports_observing_amazon':sum(c['business_amazon_observed'] for c in cells),
                     'supports_observing_other_business':sum(c['other_business_observed'] for c in cells),
                     'supports_observing_amazon_as_only_business':sum(c['business_amazon_observed'] and not c['other_business_observed'] and not c['unknown_namespace_observed'] for c in cells),
                     'supports_with_unknown_namespace':sum(c['unknown_namespace_observed'] for c in cells)}
    seal('support_fields.json',dict(models=models,role_query_unopened=role['Query_DO_NOT_OPEN'],task_evidence=evidence,
                                  interpretation='Support namespace presence only; no action, object, success, answers or Query. Never use observed namespaces as proof of required domain.'))
    print('Support packets:',sum(len(m['by_task']) for m in models.values()))
    print('Single-app candidates:',{t:d for t,d in evidence.items() if d['required_business_app_count']==1})
if __name__=='__main__':run()
