"""Rebuild coding analytical rows offline from the two locks and the archived 20 results."""
import json
from pathlib import Path
from fetch_official_results import atomic_create, load_plan, read, require, sha


def main():
    coding=Path(__file__).resolve().parent
    scale=coding.parent
    lock=sha((scale/'runs/coding/predictions.lock.json').read_bytes())
    slots,predictions=load_plan(scale,lock)
    path=coding/'unsealed'/lock/'results.json'
    document=read(path)
    require(document['prediction_lock_sha256']==lock,'Reference checksum not tied to prediction lock')
    refs={(r['task'],r['query']):r for r in document['records']}
    require(set(refs)==set(slots) and len(refs)==len(document['records']),'Reference grid incomplete or duplicate')
    for (task,q),r in refs.items():
        if r['status']=='available':
            folder=path.parent/task/q
            require(r['patch.diff']['sha256']==slots[(task,q)]['patch_sha256']==sha((folder/'patch.diff').read_bytes()),'Reference patch inconsistency')
            require(r['report.json']['sha256']==sha((folder/'report.json').read_bytes()),'Report checksum mismatch')
            upstream=read(folder/'report.json')
            value=upstream.get(task,upstream).get('resolved')
            require(isinstance(value,bool) and r['state']==('satisfied' if value else 'violated'),'Invalid functional reference')
        else:
            require(r['state'] is None,'Unavailable reference must remain missing')
    rows=[dict(domain='coding',task=r['task'],query=r['query'],arm=r['arm'],endpoint='function',state=r['state'],
               reference=refs[r['task'],r['query']]['state'],evidence=r['evidence'],reason=r['reason']) for r in predictions]
    out={'prediction_lock_sha256':lock,'reference_file':str(path.relative_to(coding)),
         'reference':'SWE-bench published exact-byte-matched functional test verdicts; missing kept as null','rows':rows}
    p=coding/'analytical_rows.json'
    atomic_create(p,(json.dumps(out,indent=2,ensure_ascii=False)+'\n').encode())
    print(f'{len(rows)} rows, SHA-256 {sha(p.read_bytes())}')


if __name__=='__main__':
    main()
