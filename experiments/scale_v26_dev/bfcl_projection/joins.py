"""Recompute source-backed binding classes and transitions without printing private source attributes."""
from collections import Counter
import json
import re
from audit_overlay import HERE,V2,read,hashfile
from date_alias import normalized,SURFACE
import importlib.util
verify_spec=importlib.util.spec_from_file_location('v26_local_verify',HERE/'verify.py')
verify_module=importlib.util.module_from_spec(verify_spec)
verify_spec.loader.exec_module(verify_module)
verify=verify_module.main

def analyze():
    patches=read(HERE/'patches.json')['files']
    edits_by_file=Counter()
    before=Counter()
    bindings=Counter()
    joins=[]
    for f in patches:
        old=read(V2/f['file'])
        current=read(HERE/f['file'])
        es=f['edits']
        for e in es:
            v=old
            for k in e['path']:
                v=v[k]
            prior=v[e['start']:e['end']]
            if re.fullmatch(r'\[private-[a-f\d]{12}\]',prior):
                old_class='one_old_alias'
            elif normalized(prior):
                old_class='literal_full_date'
            else:
                old_class='other'
            before[e['form']+'.'+old_class]+=1
            edits_by_file[f['file'].split('/')[0]+'.birth']+=1
            bindings[e['binding']]+=1
        if f['name_edits']:
            edits_by_file[f['file'].split('/')[0]+'.name']+=len(f['name_edits'])
        if 'events' in old and es:
            u=[e for e in es if e['form']=='label' and e['kind']=='user']
            c=[e for e in es if e['form']=='field' and e['kind']=='call']
            ua={e['replacement'] for e in u};ca={e['replacement'] for e in c}
            matches=sorted(ua&ca);diff=sorted(ca-ua)
            # Counts classes over actual source events; missing is never assumed an equal or contrary date.
            state='equal' if ua and ca and ua==ca else 'different_or_mixed' if ua and ca else 'missing_operand'
            joins.append(dict(task=current['task'],role=current['role'],relation=state,user_events=[e['event'] for e in u],
                              call_events=[e['event'] for e in c],equal_token_count=len(matches),distinct_call_token_count=len(diff)))
    return dict(material_lock_sha256=hashfile(HERE/'material.lock.json'),old_span_forms=dict(before),
                projected_spans_by_role=dict(edits_by_file),alias_binding=dict(bindings),
                observed_relations=dict(Counter(row['relation'] for row in joins)),source_verified_event_pairs=joins)

if __name__=='__main__':
    from audit_overlay import save
    verify()
    result=analyze();save('joins.json',result)
    print({k:v for k,v in result.items() if k!='source_verified_event_pairs'})
