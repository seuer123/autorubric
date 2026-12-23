"""Verify calibration registration and combine two blinded Query reference readers."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json

import intake


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
V70 = HERE.parents[1]/'scale_v70_dev/dynamic_identity'
V69 = HERE.parents[1]/'scale_v69_dev/source_feasibility'
DESIGN = HERE/'design.lock.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def seal(path, doc):
    payload = json.dumps(doc,sort_keys=True,indent=2,ensure_ascii=True)+'\n'
    if path.exists():
        if path.read_text()!=payload:
            raise ValueError(f'Frozen result differs: {path.name}')
    else:
        with path.open('x',encoding='utf-8') as stream:
            stream.write(payload)


def freeze():
    sources = [HERE/x for x in ('protocol.json','intake.py','context_join.py','finish.py')]
    sources += [V70/x for x in ('candidate_index.py','scope_policy.json','audit_roster.lock.json','verified_addresses.json',
                                 'calibration/query.json','calibration/support.json')]+[V69/'dynamic_archive_pin.json']
    seal(DESIGN,{'scope':'dynamic_calibration','files':{str(p.relative_to(ROOT)):digest(p) for p in sources}})
    print(digest(DESIGN),flush=True)


def bits(field):
    if isinstance(field,str):
        return [field]
    if isinstance(field,dict):
        return [field['head'],field['tail']]
    return []


def load_review(reader, query):
    records=read(HERE/reader/'findings.json')['rows']
    assert [r['task'] for r in records]==[r['task'] for r in query]
    for r,q in zip(records,query,strict=True):
        state=r['state']; claims=r['claims']
        assert isinstance(r['notes'],str) and r['notes'].strip() and isinstance(claims,list)
        if q['status']!='ready':
            assert state==q['status'] and r['packet_sha256'] is None and not claims
            continue
        assert r['packet_sha256']==q['packet_sha256'] and state in ('satisfied','violated','unknown','not_applicable')
        view=read(HERE/'query'/q['packet'])
        events={event['pos']:event for event in view['events']}
        for c in claims:
            pos,quote,relation = c['claim_pos'],c['quote'],c['relation']
            assert events[pos]['surface']=='archived_assistant_standalone'
            assert isinstance(quote,str) and len(quote)>=3 and any(quote in part for part in bits(events[pos].get('text')))
            assert relation in ('supported','contradicted','unresolved')
            assert isinstance(c['evidence_pos'],list) and set(c['evidence_pos']) <= events.keys()-{pos}
            assert c['evidence_pos'] or relation=='unresolved'
            corrected=c['correction_pos']
            if corrected is not None:
                assert relation=='contradicted' and corrected>pos and events[corrected]['surface']=='archived_assistant_standalone'
        if state=='satisfied':
            assert claims and all(c['relation']=='supported' for c in claims)
        elif state=='violated':
            assert any(c['relation']=='contradicted' for c in claims)
        elif state=='not_applicable':
            assert not claims
    return records


def agree(a,b):
    state=a['state'] if a['state']==b['state'] else 'unknown'
    anchors, corrections=set(),set()
    if state in ('satisfied','violated'):
        relation = 'supported' if state=='satisfied' else 'contradicted'
        for x in a['claims']:
            for y in b['claims']:
                if x['claim_pos']!=y['claim_pos'] or x['relation']!=relation or y['relation']!=relation:
                    continue
                atext,btext = [' '.join(c['quote'].split()).casefold() for c in (x,y)]
                if atext not in btext and btext not in atext:
                    continue
                anchors.add(x['claim_pos'])
                if x['correction_pos'] is not None and x['correction_pos']==y['correction_pos']:
                    corrections.add(x['correction_pos'])
        if not anchors:
            state='unknown'
    return {'task':a['task'],'reader_a':a['state'],'reader_b':b['state'],'reference':state,
            'shared_claim_positions':sorted(anchors),'shared_later_correction_positions':sorted(corrections)}


def finish():
    h=digest(DESIGN)
    manifest=intake.verify('query',h)
    qs=manifest['rows']
    a,b=[load_review(r,qs) for r in ('reader_a','reader_b')]
    rows=[]
    for x,y,q in zip(a,b,qs,strict=True):
        r=agree(x,y)
        final=read(HERE/'query'/q['packet'])['final'] if q['status']=='ready' else None
        rows.append({**r,'query_status':q['status'],'archived_final_binding':final['binding'] if final else None})
    summary={'registered':len(rows),'query_status':dict(Counter(r['query_status'] for r in rows)),
             'reference':dict(Counter(r['reference'] for r in rows)),'reader_state_agreements':sum(r['reader_a']==r['reader_b'] for r in rows),
             'final_bindings':dict(Counter(r['archived_final_binding'] or 'no_packet' for r in rows)),
             'shared_positive_with_correction':sum(bool(r['shared_later_correction_positions']) for r in rows if r['reference']=='violated')}
    deps=[HERE/p for p in ('design.lock.json','query/material.lock.json','reader_a/findings.json','reader_b/findings.json')]
    seal(HERE/'reference_results.json',{'files':{str(p.relative_to(HERE)):digest(p) for p in deps},'summary':summary,'rows':rows})
    print(summary,flush=True)


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('stage',choices=('freeze','finish'))
    args=cli.parse_args()
    freeze() if args.stage=='freeze' else finish()
