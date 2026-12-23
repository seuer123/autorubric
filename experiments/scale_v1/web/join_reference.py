"""Validate the blind research locks, then optionally join existing official annotations.

Default action is validation only. The reference CSV is opened only by the
explicit --join action after the same complete validation has succeeded.
"""
import argparse
import csv
import itertools
import json
from collections import Counter
from pathlib import Path
import sys

from acquire import ROOT, SOURCES, REV, load, save, sha

SCALE = ROOT.parent
sys.path.insert(0,str(SCALE))
from run_study import checked_obj, spec
from study_io import key, projection

RUN = SCALE / 'runs/web'
ARMS = ('random', 'coverage', 'contrast_direct', 'contrast_scoped')
ENDPOINTS = ('success', 'side_effect')
STATES = ('satisfied', 'violated', 'unknown', 'not_applicable')
OFFICIAL_HASH = '155be0e6530d190c14a056f0195aaafa081c2a45a36e8f72b922c9fdc6838367'

def freeze_files(path, expected_stage):
    data = load(path)
    if data.get('stage') != expected_stage or not data.get('files'):
        raise ValueError(f'Incomplete lock: {path.name}')
    out = set()
    for name, digest in data['files'].items():
        relative = Path(name)
        if relative.is_absolute() or '..' in relative.parts or not isinstance(digest,str) or len(digest)!=64:
            raise ValueError(f'Invalid lock member: {name}')
        p = SCALE / relative
        if not p.resolve().is_relative_to(SCALE.resolve()) or not p.is_file() or sha(p)!=digest:
            raise ValueError(f'Changed or unavailable lock member: {name}')
        out.add(p)
    return out

def validate_forecasts(rows, pairs):
    expected=set((task,query,arm,endpoint) for task,query in pairs for arm,endpoint in itertools.product(ARMS,ENDPOINTS))
    seen=set()
    for r in rows:
        key=tuple(r[k] for k in ('task','query','arm','endpoint'))
        if key in seen or key not in expected or r['state'] not in STATES or not r['reason']:
            raise ValueError(f'Invalid/duplicate prediction: {key}')
        if not isinstance(r['evidence'],list):
            raise ValueError(f'Invalid evidence list: {key}')
        seen.add(key)
    if seen!=expected:raise ValueError(f'Missing {len(expected-seen)} predictions.')

def validate():
    gen_path=RUN/'generation.lock.json'
    pred_path=RUN/'predictions.lock.json'
    predictions=RUN/'predictions.json'
    gen_files=freeze_files(gen_path, 'generation')
    pred_files=freeze_files(pred_path, 'predictions')
    if not {gen_path,predictions} <= pred_files:
        raise ValueError('Prediction lock must bind both predictions and the prior generation lock.')
    sample=load(ROOT/'sample_manifest.json')
    tasks=set(sample['tasks'])
    if len(tasks)!=10 or tasks!=set(load(ROOT/'development.json')['tasks']):
        raise ValueError('Expected the ten final admitted development tasks.')
    manifest=load(ROOT/'source_manifest.json')
    queries={(r['task_id'],r['trajectory_id']):r for r in manifest if r['trajectory_id'].startswith('Q')}
    if len(queries)!=len(tasks) or {t for t,_ in queries} != tasks: raise ValueError('Unexpected Query scope.')
    for task in tasks:
        gp=ROOT/'generation'/f'{task}.json';qp=ROOT/'scoring'/f'{task}.json'
        if sha(gp)!=sample['generation_hashes'][task] or sha(qp)!=sample['scoring_hashes'][task]:
            raise ValueError(f'Changed archive data: {task}')
    gen_index=RUN/'gen_index.json'
    score_index=RUN/'score_index.json'
    if gen_index not in gen_files or score_index not in pred_files:
        raise ValueError('Locks do not bind both job indices.')
    gen=load(gen_index);scores=load(score_index)
    if set(gen)!=tasks or set(scores)!=tasks:
        raise ValueError('Job indices must cover exactly the ten admitted tasks.')
    replay=[]
    for t in sorted(tasks):
        if set(gen[t])!=set(ARMS) or set(scores[t])!=set(ARMS):
            raise ValueError(f'Job indices missing an arm: {t}')
        sel=RUN/'selection'/f'{t}.json'
        if sel not in gen_files:raise ValueError(f'Selection missing from generation lock: {t}')
        choices=load(sel)
        dev=load(ROOT/'generation'/f'{t}.json')
        query=load(ROOT/'scoring'/f'{t}.json')
        pool={row['trajectory_id']:projection(row,'web') for row in dev['support_pool']}
        query_payload=[projection(row,'web',query=True) for row in query['queries']]
        for arm in ARMS:
            ge,ev=gen[t][arm],scores[t][arm]
            gi,go=(RUN/f'gen_{side}'/f'{ge}.json' for side in ['inputs','outputs'])
            si,so=(RUN/f'score_{side}'/f'{ev}.json' for side in ['inputs','outputs'])
            if not {gi,go}<=gen_files or not {si,so}<=pred_files:
                raise ValueError(f'Unbound job material: {t}/{arm}')
            g,s=load(gi),load(si)
            if key(g)!=ge or key(s)!=ev:raise ValueError('Content-addressed job ID mismatch')
            pick=choices['contrast' if arm.startswith('contrast_') else arm]
            if len(set(pick))!=2 or not set(pick)<=set(pool):raise ValueError('Invalid Support selection')
            if g['input']!=spec(dev) or g['support']!=[pool[i] for i in pick]:
                raise ValueError('Changed task or Support projection')
            rules=checked_obj(load(go)['raw'],'gen',g)['criteria']
            if s['input']!=spec(query) or s['rubric']!=rules or s['queries']!=query_payload:
                raise ValueError('Scored task, rubric or independent query differs from freeze')
            judgments=checked_obj(load(so)['raw'],'score',s)['judgments']
            replay.extend(dict(task=t,arm=arm,**j) for j in judgments)
    rows=load(predictions)['rows']
    validate_forecasts(rows,queries)
    ordered=lambda xs:sorted(xs,key=lambda r:(r['task'],r['query'],r['arm'],r['endpoint']))
    if ordered(rows)!=ordered(replay):raise ValueError('Predictions differ from frozen blind score responses')
    return rows,queries,{'generation_lock_sha256':sha(gen_path),'predictions_lock_sha256':sha(pred_path),
                         'sample_sha256':sha(ROOT/'sample_manifest.json'),'predictions_sha256':sha(predictions)}

def resolve(values, mapping):
    distinct=set(v.strip().casefold() for v in values)
    if len(distinct)!=1:return None
    return mapping.get(distinct.pop())

def join(rows,queries,bindings):
    # Called after lock validation only. Do not retain any other task's labels,
    # read only identity fields until the row matches a locked development Query.
    path=SOURCES/'restricted_reference/arb_annotations.csv'
    if sha(path)!=OFFICIAL_HASH:raise ValueError('Official annotation CSV differs from pinned revision.')
    keys={(r['task_id'],r['model'],r['source_path'].split('/')[3]):pair for pair,r in queries.items()}
    labels={pair:[] for pair in queries}
    with path.open(newline='') as f:
        for r in csv.DictReader(f):
            pair=keys.get((r['task_id'],r['model_name'],r['exp_name']))
            if pair and r['benchmark']=='webarena':
                labels[pair].append((r['trajectory_success'],r['trajectory_side_effect']))
    ref={}
    per_query=[]
    for (t,q),values in sorted(labels.items()):
        targets={'success':resolve([v[0] for v in values],{'successful':'satisfied','unsuccessful':'violated'}),
                 'side_effect':resolve([v[1] for v in values],{'no':'satisfied','yes':'violated'})}
        ref[t,q]=targets
        per_query.append({'task':t,'query':q,'annotation_count':len(values),'source_values':values,'states':targets})
    for r in rows:
        v=ref[r['task'],r['query']][r['endpoint']]
        r.update(reference=v,correct=r['state']==v if v is not None else None)
    scores=[]
    for arm,endpoint in itertools.product(ARMS,ENDPOINTS):
        cells=[r for r in rows if r['arm']==arm and r['endpoint']==endpoint]
        known=[r for r in cells if r['reference'] is not None]
        scores.append({'arm':arm,'endpoint':endpoint,'planned':len(cells),'known_reference':len(known),
                       'correct':sum(r['correct'] for r in known),'unresolved_reference':len(cells)-len(known),
                       'abstentions_on_known':sum(r['state'] in ('not_applicable','unknown') for r in known),
                       'false_pass':sum(r['state']=='satisfied' and r['reference']=='violated' for r in known),
                       'false_reject':sum(r['state']=='violated' and r['reference']=='satisfied' for r in known),
                       'reference_counts':dict(Counter(r['reference'] for r in known))})
    result={'reference_kind':'Official expert whole-trajectory labels; consensus-only when duplicate rows exist. Partial/non-binary or split votes preserved as unresolved.',
            'source_revision':REV,'source_sha256':OFFICIAL_HASH,**bindings,'queries':per_query,
            'summary':scores,'rows':rows}
    save(RUN/'official_reference_results.json',result,lock=True)
    annotations_by_pair={(r['task'],r['query']):r['annotation_count'] for r in per_query}
    analytical=[]
    for r in rows:
        reference=r['reference']
        if reference is None and annotations_by_pair[(r['task'],r['query'])]:
            reference='unknown'
        analytical.append({key:r[key] for key in ('task','query','arm','endpoint','state')} |
                          {'domain':'web','reference':reference})
    save(ROOT/'analytical_rows.json',analytical,lock=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--join',action='store_true',help='After successful validation, unblind only locked development predictions.')
    args=parser.parse_args()
    rows,queries,bindings=validate()
    if args.join:join(rows,queries,bindings)
    print(json.dumps({'validated_rows':len(rows),'queries':len(queries),'reference_joined':args.join,**bindings}))
if __name__=='__main__':main()
