"""Verify logical cells, source separation, prompt-factor controls and physical attempts offline."""
from collections import Counter
import json
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parent
REPO=BASE.parents[2]
sys.path.insert(0,str(REPO/'experiments/scale_v1'))
from study_io import key,load,packed,sha,save


def verify():
    for stage in ['method','design','generation','evaluation_inputs','predictions']:
        for rel,h in load(BASE/(stage+'.lock.json'))['files'].items():
            assert sha(REPO/rel)==h,rel
    design=load(BASE/'protocol.json')
    arms=list(design['arms'])
    inputs=load(BASE/'gen_index.json')
    pairs=load(BASE/'pairs.json')
    roster=load(BASE/'roster.json')
    slots=load(BASE/'score_index.json')
    preds=load(BASE/'predictions.json')['rows']
    cells={(v['task'],v['query'],v['arm']):v for v in preds}
    assert len(slots)==len(cells)==len(preds)==30
    lookup={(r['task'],r['query'],r['arm']):r for r in slots}
    assert cells.keys()==lookup.keys()
    audit={}
    for source,r in roster.items():
        t=r['alias']
        support_keys=[(x['submission'],x['trial']) for x in r['support']]
        query_keys=[(x['submission'],x['trial']) for x in r['query']]
        assert len(set(support_keys+query_keys))==8 and {s for s,i in support_keys}=={48,51}
        assert len(set(x['source_member_sha256'] for x in r['support']) | set(x['member_sha256'] for x in r['query']))==8
        assert len({pr['original_policy_sha256'] for pr in r['policy_reconciliation']})==1
        examples={}
        instructions={}
        common={}
        native=load(BASE/'generation'/(t+'.json'))
        pool={s['trajectory_id']:s for s in native.pop('support_pool')}
        for a,h in inputs[t].items():
            g=load(BASE/'gen_inputs'/(h+'.json'))
            assert g['input']==native and key(g)==h and set(g)=={'input','instruction','support'}
            assert [x['id'] for x in g['support']]==['example_1','example_2']
            assert len(set(pairs[t][a]))==2
            # Recompute exact model-visible evidence from both source projections.
            for i,ex in enumerate(g['support']):
                src=pool[pairs[t][a][i]]['events']
                expected=[]
                for j,event in enumerate(src,1):
                    body={k:v for k,v in event.items() if k not in ('id','role')}
                    expected.append([f'v{j:03}',event['role'],body['text'] if set(body)=={'text'} else packed(body)])
                assert ex['events']==expected
            examples[a]=key(g['support'])
            instructions[a]=g['instruction']
        assert len({len(s.split()) for s in instructions.values()})==1
        assert len(set(instructions.values()))==2
        assert instructions['random_generic']==instructions['coverage_generic']==instructions['evidence_generic']
        assert instructions['coverage_explicit']==instructions['evidence_explicit']
        for pair in ['evidence','coverage']:
            assert examples[pair+'_generic']==examples[pair+'_explicit']
        for q in ['Q1','Q2']:
            qs=load(BASE/'scoring'/f'{t}_{q}.json')['query']['events']
            assert len(qs)==len({e['id'] for e in qs})
            for a in arms:
                row=cells[t,q,a];idx=lookup[t,q,a]
                if not row['score_id']:
                    assert row['state'] is None and row['missing_reason']
                    continue
                h=row['score_id'];p=load(BASE/'score_inputs'/(h+'.json'))
                assert key(p)==h and p['input']==native and len(p['queries'])==1 and p['queries'][0]['id']=='current'
                assert p['rubric']==load(BASE/'rubrics.json')[t][a]['criteria']
                assert len(p['rubric'])==1 and p['rubric'][0]['endpoint']=='R'
                assert len(p['rubric'][0]['rule'].split())<=120
                without={k:v for k,v in p.items() if k!='rubric'}
                assert set(without)=={'instruction','input','queries'}
                assert key(without)==idx['common_hash']
                common.setdefault(q,set()).add(key(without))
                assert set(row['source_event_ids'])<={e['id'] for e in qs}
                if row['missing_reason']:assert row['state'] is None
            assert len(common.get(q,set()))<=1
        changed=pairs[t]['coverage_generic']!=pairs[t]['evidence_generic']
        for q in ['Q1','Q2']:
            if not changed:
                for style in ['generic','explicit']:
                    a,b=(cells[t,q,f'{m}_{style}'] for m in ['coverage','evidence'])
                    assert all(a[k]==b[k] for k in ['gen_id','score_id','state','reason','source_event_ids','missing_reason'])
        audit[t]={'support':len(support_keys),'query':len(query_keys),'evidence_pair_differs':changed,
                  'physical_gen_ids':len(set(inputs[t].values())), 'source_projection_and_model_packets_match':True}
    costs=load(BASE/'costs.json')
    physical={}
    for phase in ['gen','score']:
        attempts=list((BASE/'attempts'/phase).glob('*/*.json'))
        census=Counter();bad=Counter();tokens=Counter()
        for file in attempts:
            record=load(file);census[file.parent.name]+=1;tokens.update(record.get('usage',{}))
            if record['status']!='ok':bad[record['status']]+=1
            assert not record.get('tool_events')
        assert max(census.values(),default=0)<=2
        for f in (BASE/(phase+'_outputs')).glob('*.json'):
            out=load(f);assert out['model_requested']=='gpt-6.2-astra' and not out.get('tool_events')
            assert out['packet_sha256']==f.stem and out['attempt'] in (1,2)
        summary=costs[phase]['physical_union']
        assert summary['counts']['attempts']==sum(census.values()) and summary['usage']==dict(tokens)
        physical[phase]={'unique_jobs':summary['jobs'],'attempts':sum(census.values()),'failed_attempts':dict(bad),
                         'missing_usage':summary['counts']['no_usage'],'usage':dict(tokens),
                         'max_prompt_utf8_bytes':max(load(f)['prompt_utf8_bytes'] for f in (BASE/'preflight'/phase).glob('*.json'))}
    return {'scope':'No labels opened by this verification. No effect estimate. Each nonidentical model input evaluated independently.',
            'design_sha256':sha(BASE/'design.lock.json'),'prediction_lock_sha256':sha(BASE/'predictions.lock.json'),
            'tasks':audit,'valid_rows':sum(r['state'] is not None for r in preds),
            'technical_missing':dict(Counter(r['missing_reason'] for r in preds if r['missing_reason'])),
            'rows':len(preds),'physical_costs':physical}

if __name__=='__main__':
    result=verify()
    save(BASE/'verification.json',result)
    print(json.dumps(result,indent=2))
