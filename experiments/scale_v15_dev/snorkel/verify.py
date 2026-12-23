"""Independent role integrity, release fingerprints, and two storage-safe witness counts."""
from collections import Counter
from pathlib import Path
import json,sys
from inventory import HERE,V8,EXP,read,sha,main as replay,save
import duckdb
def check(create):
    replay(False)
    summary=read(HERE/'summary.json');pool=read(HERE/'pools.json');tracks={r['index']:r for r in read(HERE/'tracks.json')}
    source=duckdb.connect();p=str(HERE/'source.parquet')
    grouped=source.execute("select task_id,count(*),count(distinct model) from read_parquet(?) where version='original' group by task_id",[p]).fetchall()
    assert len(grouped)==50 and sum(n for t,n,m in grouped)==505 and all(m==7 for _,_,m in grouped)
    for r in pool:
        for name,block in r['pools'].items():
            if block is None:continue
            s,q=block['S'],block['Q']
            assert len(s)==(8 if '8S' in name else 4) and len(q)==2
            assert len({v for _,v in q})==2 and len({v for _,v in s})>=4
            assert not {v for _,v in q}&{v for _,v in s}
            h=set();anchors=[]
            for i,mo in s+q:
                x=tracks[i];assert x['task']==r['task'] and x['model']==mo
                h.add(x['visible_sha256']);anchors.append(set(x['prewrite_singleton_object_receipt_hashes']))
                if name.startswith('strict'):assert x['strict_singleton_alignment']
            assert len(h)==len(s)+len(q) and sorted(set.intersection(*anchors))==block['shared_prewrite_hashes']
    missing=Counter()
    for rows, in source.execute("select trace from read_parquet(?) where version='original'",[p]).fetchall():
        for i,m in enumerate(rows):
            if m['tool_calls'] and (i+1==len(rows) or rows[i+1]['role']!='tool'):
                missing.update(k['name'] for k in json.loads(m['tool_calls']))
    obj=read(HERE/'release_objects.json');pa=next(r for r in read(V8/'policy_evidence.json')['rows'] if r['domain']=='airline')
    assert sha(HERE/'verified_policy.md')==pa['sha256']
    extra={'unanswered_business_calls':dict(missing),'same_static_release_objects':obj['equal_git_objects'],'policy_sha256':pa['sha256'],
           'matching_new_model_names_vs_v8_two_tau2_submissions':['gpt-5.2','claude-opus-4-5'],
           'tracks_from_five_other_named_models':sum(v for k,v in summary['models'].items() if k not in ('gpt-5.2','claude-opus-4-5')),
           'strict_4S2Q_tasks_with_all_selected_same_prewrite_read':[r['task'] for r in pool if r['pools']['strict_receipt_4S2Q'] and r['pools']['strict_receipt_4S2Q']['all_selected_share_prewrite_object_receipt']],
           'strict_8S2Q_tasks':[r['task'] for r in pool if r['pools']['strict_receipt_8S2Q']]}
    save('crosscheck.json',extra,create)
    if (HERE/'delivery.lock.json').exists():
        for name,digest in read(HERE/'delivery.lock.json')['files'].items():
            assert sha(EXP/name)==digest,name
    print(extra)
if __name__=='__main__':check('--create' in sys.argv)
