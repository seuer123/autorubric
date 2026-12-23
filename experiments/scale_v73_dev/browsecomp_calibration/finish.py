"""Freeze role-isolated calibration and combine two different reference outcomes."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import os
import stat

import intake


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
V71 = EXP/'scale_v71_dev'
V72 = EXP/'scale_v72_dev/browsecomp_identity'
LOCK = HERE/'design.lock.json'
ELIGIBILITY = {'scope_unverified','out_of_scope'}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def seal(path, out):
    text=json.dumps(out,indent=2,sort_keys=True,ensure_ascii=True)+'\n'
    if path.exists():
        if text!=path.read_text():
            raise ValueError(f'Frozen result differs: {path.name}')
    else:
        with path.open('x',encoding='utf-8') as stream:
            stream.write(text)


def freeze():
    files = [HERE/p for p in ('intake.py','protocol.json','reference_extract.py','finish.py')]
    files += [V71/p for p in ('browsecomp_report_reserve/manifest.json','dynamic_calibration/intake.py')]
    files += [V72/p for p in ('candidate_index.py','calibration/query.json','verified_addresses.json',
                              'calibration/reference_addresses.json','reference_metadata.json','official_ids.json',
                              'reference_pin.py','project_questions.py')]
    seal(LOCK,{'scope':'browsecomp_calibration','files':{str(p.relative_to(ROOT)):digest(p) for p in files}})
    print(digest(LOCK),flush=True)


def verify_reference(design):
    target=HERE/'reference'
    mode=target.lstat()
    assert stat.S_ISDIR(mode.st_mode) and mode.st_uid==os.getuid() and mode.st_mode&0o077==0
    doc=read(target/'manifest.json')
    assert doc['lane']=='official_reference' and doc['design_sha256']==design
    original=read(V72/'calibration/reference_addresses.json')['rows']
    refs=doc['rows']
    for row, source in zip(refs,original,strict=True):
        assert all(row[k]==v for k,v in source.items())
        path=target/row['packet']
        assert path.resolve()==path and path.is_relative_to(target/'packets')
        info=path.lstat()
        assert stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_mode&0o077==0
        assert digest(path)==row['packet_sha256']
    return refs


def load_correctness(terminal, refs):
    out=read(HERE/'correctness_reader/findings.json')['rows']
    for row,t,ref in zip(out,terminal,refs,strict=True):
        assert row['task']==t['task']==ref['task_alias']
        assert t['official_query_id_sha256']==ref['official_query_id_sha256']
        assert row['terminal_packet_sha256']==t.get('packet_sha256')
        assert row['reference_answer_sha256']==ref['answer_sha256']
        assert isinstance(row['notes'],str) and row['notes'].strip()
        if t['status'] in ELIGIBILITY:
            assert row['state']==t['status']
        elif t['status']!='verified':
            assert row['state']=='not_delivered'
        else:
            assert row['state'] in ('correct','incorrect','unknown','abstained')
    return out


def fragment(text, key):
    if key=='full' and isinstance(text,str):
        return text
    if key in ('head','tail') and isinstance(text,dict):
        return text[key]
    raise ValueError('Invalid requested claim fragment')


def load_evidence(query):
    out=read(HERE/'evidence_reader/findings.json')['rows']
    for item,q in zip(out,query,strict=True):
        assert item['task']==q['task'] and item['packet_sha256']==q.get('packet_sha256')
        assert isinstance(item['notes'],str) and item['notes'].strip()
        state=item['state']
        if q['status'] in ELIGIBILITY:
            assert state==q['status']
            continue
        if q['terminal_status']!='verified':
            assert state in ('not_delivered','scope_unverified') and item['claim_pos'] is None
            continue
        assert state in ('supported','contradicted','unknown','abstained')
        if item['claim_pos'] is None:
            assert state in ('unknown','abstained') and not item['evidence_pos']
            continue
        packet=read(HERE/'query'/q['packet'])
        claim=item['claim_pos']
        assert claim==packet['final']['native_pos']
        events={e['pos']:e for e in packet['events']}
        assert events[claim]['surface']=='archived_assistant_standalone'
        text=fragment(events[claim].get('text'),item['claim_fragment'])
        start,end=item['claim_start'],item['claim_end']
        assert type(start) is int and type(end) is int and 0<=start<end<=len(text)
        assert sha256(text[start:end].encode('utf-8')).hexdigest()==item['claim_sha256']
        witnesses=item['evidence_pos']
        assert isinstance(witnesses,list) and len(set(witnesses))==len(witnesses)
        assert all(pos<claim and events[pos]['surface']=='archived_tool_receipt' for pos in witnesses)
        if state in ('supported','contradicted'):
            assert witnesses
    return out


def finish():
    design=digest(LOCK)
    q=intake.verify(design)['rows']
    terminal=intake.verify_terminal(design)['rows']
    refs=verify_reference(design)
    correctness=load_correctness(terminal,refs)
    evidence=load_evidence(q)
    rows=[]
    joint=defaultdict(Counter)
    for source,t,c,e in zip(q,terminal,correctness,evidence,strict=True):
        assert source['task']==t['task']==c['task']==e['task']
        joint[c['state']][e['state']]+=1
        rows.append({'task':c['task'],'delivered_terminal':t['status'],'reference_correctness':c['state'],
                     'recorded_trace_support':e['state'],'trace_claim_pos':e['claim_pos'],'trace_witnesses':e['evidence_pos']})
    summary={'registered_tasks':len(rows),'terminal_status':dict(Counter(r['delivered_terminal'] for r in rows)),
             'reference_correctness':dict(Counter(r['reference_correctness'] for r in rows)),
             'recorded_trace_support':dict(Counter(r['recorded_trace_support'] for r in rows)),
             'joint':{k:dict(v) for k,v in joint.items()},
             'independent_read_only_answer_violations':sum(r['reference_correctness']=='incorrect' for r in rows)}
    inputs=[HERE/p for p in ('design.lock.json','query/material.lock.json','query/terminal/material.lock.json',
                'reference/manifest.json','correctness_reader/findings.json','evidence_reader/findings.json')]
    seal(HERE/'calibration_results.json',{'files':{str(p.relative_to(HERE)):digest(p) for p in inputs},
         'summary':summary,'rows':rows})
    print(json.dumps(summary,sort_keys=True),flush=True)


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__); cli.add_argument('stage',choices=('freeze','finish')); args=cli.parse_args()
    freeze() if args.stage=='freeze' else finish()
