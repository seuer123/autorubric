"""Join exact BrowseComp+ candidate identities to independently sourced query IDs."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re


HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
ROOT = EXP.parent
PIN = EXP/'scale_v71_dev/browsecomp_report_reserve/manifest.json'
ROLES = ('S1','S2','S3','Q1')
HEX = re.compile(r'[0-9a-f]{64}\Z')
DESIGN = HERE/'design.lock.json'


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def seal(path, value):
    payload=json.dumps(value,sort_keys=True,indent=2,ensure_ascii=True)+'\n'
    if path.exists():
        if path.read_text()!=payload:
            raise ValueError(f'Frozen result differs: {path.name}')
    else:
        with path.open('x',encoding='utf-8') as stream:
            stream.write(payload)


def freeze():
    docs=[HERE/n for n in ('protocol.json','join.py','download.py','candidate_index.py','reference_pin.py',
                           'reference_metadata.json','official_ids.json')]+[PIN]
    if (HERE/'official_question_map.json').exists():
        docs.extend([HERE/'project_questions.py',HERE/'official_question_map.json'])
    seal(DESIGN,{'scope':'Read-only report transfer identity and shape',
         'files':{str(path.relative_to(ROOT)):digest(path) for path in docs}})
    print(digest(DESIGN),flush=True)


def verify():
    for rel,h in read(DESIGN)['files'].items():
        path=(ROOT/rel).resolve()
        assert path.is_relative_to(ROOT) and digest(path)==h,rel


def official_mapping(official):
    path=HERE/'official_question_map.json'
    if str(path.relative_to(ROOT)) not in read(DESIGN)['files']:
        return {},{}
    data=read(path)
    assert data['official_ids_sha256']==digest(HERE/'official_ids.json')
    rows=data['rows']
    assert {r['query_id_sha256'] for r in rows}==official and len(rows)==len(official)
    exact={r['question_sha256']:r['query_id_sha256'] for r in rows}
    stripped={r['question_stripped_sha256']:r['query_id_sha256'] for r in rows}
    assert len(exact)==len(stripped)==len(official)
    return exact,stripped


def address(row):
    return {k:v for k,v in row.items() if k not in ('question_sha256','question_stripped_sha256','query_id_sha256','publisher_task_sha256')}


def split(registered, revision):
    def seed(r):
        return sha256(('browsecomp_report_transfer_calibration_v1:'+revision+':'+r['official_query_id_sha256']).encode('ascii')).hexdigest()
    ordered=sorted(registered,key=seed)
    calibration=ordered[:24] if len(ordered)>24 else []
    reserved=ordered[24:] if calibration else ordered
    for cohort, rows in [('calibration',calibration),('unopened_reserve',reserved)]:
        folder=HERE/cohort
        folder.mkdir(exist_ok=True)
        prefix='bcp_cal' if cohort=='calibration' else 'bcp_res'
        for lane,slots in [('support',ROLES[:-1]),('query',ROLES[-1:])]:
            seal(folder/f'{lane}.json',{'archive_revision':revision,'scope':cohort,
                 'no_candidate_or_reference_bodies_exposed_in_registration':True,'rows':[
                 {'task_alias':f'{prefix}{i:03d}',
                  'question_sha256':t['question_sha256'],'official_query_id_sha256':t['official_query_id_sha256'],
                  'roles':{r:t['roles'][r] for r in slots}} for i,t in enumerate(rows,1)]})
    return len(calibration),len(reserved)


def join():
    verify()
    pin=read(PIN)
    raw=read(HERE/'candidate_index.json')
    assert raw['revision']==pin['revision'] and raw['archive_pin_sha256']==digest(PIN)
    official_rows=read(HERE/'official_ids.json')
    official=set(official_rows['query_id_sha256'])
    assert len(official)==official_rows['count']==830 and all(HEX.fullmatch(i) for i in official)
    exact, stripped=official_mapping(official)
    groups={}; stats={}
    for role in ROLES:
        archive=raw['archives'][role]; item=pin['roles'][role]; rows=raw['rows'][role]
        assert archive['bytes']==item['bytes'] and archive['sha256']==item['lfs_sha256'] and len(rows)==830
        offset=0; by_question={}
        for i,row in enumerate(rows,1):
            q=row['question_sha256']; assert HEX.fullmatch(q) and q not in by_question
            assert row['ordinal']==i and row['offset']==offset and row['bytes']>0
            offset+=row['bytes']; by_question[q]=row
        assert offset==item['bytes']
        groups[role]=by_question
        termination=Counter(r['termination'] for r in rows)
        assert dict(termination)==item['publisher_terminations']
        stats[role]={'model':item['model'],'questions':len(by_question),'termination':dict(termination),
                     'final_structurally_present':sum(r['final_present'] for r in rows),
                     'terminal_standalone_present':sum(bool(r.get('terminal_standalone_present')) for r in rows),
                     'bound_receipt_present':sum((r['bound_receipt_count'] or 0)>0 for r in rows),
                     'explicit_native_query_ids':sum(bool(r.get('query_id_sha256')) for r in rows)}
    common=set.intersection(*(set(g) for g in groups.values()))
    union=set.union(*(set(g) for g in groups.values()))
    registered=[]; unlinked=[]; outcomes=Counter(); mapped=set()
    for question in sorted(common):
        rich={k:g[question] for k,g in groups.items()}
        entries=list(rich.values())
        explicit={row.get('query_id_sha256') for row in entries if row.get('query_id_sha256')}
        official_id=exact.get(question)
        kind='official_exact_question_digest' if official_id else None
        if not official_id and stripped:
            hashes={e['question_stripped_sha256'] for e in entries}
            if len(hashes)==1:
                official_id=stripped.get(next(iter(hashes)))
                if official_id:
                    kind='publisher_documented_strip_digest'
        if not official_id and len(explicit)==1 and all(row.get('query_id_sha256') for row in entries):
            official_id=next(iter(explicit)); kind='exact_explicit_query_id'
        if official_id and (official_id not in official or explicit-{official_id} or official_id in mapped):
            raise ValueError('Conflicting or duplicate independent official identity')
        row={'question_sha256':question,'roles':{role:address(r) for role,r in rich.items()}}
        if official_id:
            mapped.add(official_id); outcomes[kind]+=1
            registered.append({**row,'official_query_id_sha256':official_id,'identity_link':kind})
        else:
            outcomes['unresolved_official_identity']+=1
            unlinked.append(row)
    cal, reserve=split(registered,pin['revision'])
    results={'archives':stats,'question_union':len(union),'exact_four_way_questions':len(common),
             'official_independent_query_ids':len(official),'reference_identity_link':dict(outcomes),
             'independently_linked_four_way_questions':len(registered),'registered_calibration':cal,'registered_reserve':reserve,
             'all_four_final_and_bound_receipt_on_same_task':sum(all(groups[r][q]['final_present'] and
                 (groups[r][q]['bound_receipt_count'] or 0)>0 for r in ROLES) for q in common),
             'all_four_terminal_standalone_and_bound_receipt_on_same_task':sum(all(
                 groups[r][q].get('terminal_standalone_present') and
                 (groups[r][q]['bound_receipt_count'] or 0)>0 for r in ROLES) for q in common)}
    seal(HERE/'identity_census.json',{'summary':results,'design_sha256':digest(DESIGN),
         'candidate_index_sha256':digest(HERE/'candidate_index.json'),'official_ids_sha256':digest(HERE/'official_ids.json')})
    seal(HERE/'role_addresses.json',{'design_sha256':digest(DESIGN),'registered':registered,'unlinked':unlinked})
    print(json.dumps(results,sort_keys=True),flush=True)


if __name__=='__main__':
    p=ArgumentParser(description=__doc__); p.add_argument('stage',choices=('freeze','join')); args=p.parse_args()
    freeze() if args.stage=='freeze' else join()
