"""Independent release, split, paired score and modified runner checks."""
from prepare import *
from collections import Counter

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def verify():
    plan=table(ROOT/'plan.csv')
    assert len(plan)==len({r['task'] for r in plan})==len({r['query'] for r in plan})==341
    jobs={r['id']:r for r in table(R/'index.csv')}
    allqueries={p['query'] for p in plan}
    assert digest(OLD/'private/autorubric-local-14770-public.tar.gz')==read(OLD/'verified.json')['sha256']
    stats=defaultdict(Counter)
    rows=[]
    for p in plan:
        folder=P/'results'/p['token']
        c=stats[p['split']]
        q=jobs[p['query']]
        assert q['role']=='query' and q['alias']=='q38_27b' and q['task_id']==p['task']
        ids=[set(p[x].split('|')) for x in ['A','B']]
        assert len(ids[0]&ids[1])==1 and len(ids[0])==len(ids[1])==5
        assert len({jobs[k]['alias'] for k in ids[0]})==5
        assert {jobs[k]['alias'] for k in ids[1]}=={'q35_35b'}
        assert {jobs[k]['repeat'] for k in ids[1]}==set('12345')
        assert {jobs[k]['repeat'] for k in ids[0]}=={'1'}
        for k in ids[0]|ids[1]|{p['query']}:
            raw=read(R/(k+'.json'))
            fingerprint=raw.pop('sha256')
            assert sha(json.dumps(raw,sort_keys=True,ensure_ascii=False,allow_nan=False,
                                  separators=(',',':')))==fingerprint==jobs[k]['sha256']
            assert raw['job']['task_id']==p['task'] and raw['job']['id']==k
        for k in ids[0]|ids[1]:
            assert jobs[k]['role']=='support' and jobs[k]['task_id']==p['task'] and k not in allqueries
        keys=['goal','policy','domain']
        inp=P/'inputs'/p['token']
        query=read(inp/'query.json')
        assert set(query)==set(keys+['obs'])
        for a in ['A','B']:
            gen=read(inp/(a+'.json'))
            assert set(gen)==set(keys+['examples']) and all(gen[k]==query[k] for k in keys)
            assert p['query'] not in gen['examples'] and len(re.findall(r'(?m)^Example \d+\n',gen['examples']))==5
        if not (folder/'counter.json').exists():continue
        rules=read(folder/'rules.json');votes=read(folder/'judgments.json');alt=read(folder/'counter.json')
        assert alt['version']==digest(ROOT/'counterbalance.py') and votes['version']==digest(ROOT/'infer.py')
        if alt['prior']:
            c['repeated']+=1
            c['identical_repeated']+=alt['repeat_equal']
        else:
            assert votes['runner']==alt['version']
        assert set(votes['scores'])==set(alt['scores'])=={'direct','A','B'}
        c['cases']+=1
        c['identical_rubrics']+=int(rules['A']['text']==rules['B']['text'])
        for a in ['A','B']:
            text=rules[a]['text']
            c['rules']+=1
            c['three_checks']+=bool(re.search(r'(?m)^\s*3[.)]',text))
            c['max_length']+=rules[a]['n']==76
        out=dict(token=p['token'],split=p['split'])
        for f in ['query','A','B']:out['input_'+f]=digest(inp/(f+'.json'))
        for f in ['rules','judgments','counter']:out['output_'+f]=digest(folder/(f+'.json'))
        for a,r in votes['scores'].items():
            assert r['decision']==int(r['yes_minus_no']>0)
            v=alt['scores'][a]
            assert v['decision']==int((v['first']+v['second'])>0)
        rows.append(out)
    print(dict(stats))
    if len(rows)<341:return
    cases=table(ROOT/'cases.csv')
    assert len(cases)==len(set(x['task'] for x in cases))
    for r in table(ROOT/'scores.csv'):
        if r['subset']!='all':continue
        g=[x for x in cases if x['split']==r['split']]
        assert len(g)==int(r['n'])
        assert sum(x[r['arm']]==x['target'] for x in g)==int(r['correct'])
    evidence=table(ROOT/'django_final.csv')
    assert len(evidence)==len({r['task'] for r in evidence})==84
    assert len(cases)==257+sum(e['status']!='unknown' for e in evidence)
    assert {x['task'] for x in cases}=={p['task'] for p in plan}-{e['task'] for e in evidence if e['status']=='unknown'}
    for e in evidence:
        assert e['version']==digest(ROOT/'django_eval.py')
        if e['status']=='unknown':continue
        assert int(e['base_fails'])>0 and e['targets']==e['gold_hits']
        assert e['masked']=='0'
        if e['status']=='pass':assert e['model_hits']==e['targets'] and not int(e['regressions'])
    write(ROOT/'hashes.csv',rows)
    save(ROOT/'audit.json',dict(groups=stats,scored=len(cases),planned=len(plan),
        plan=digest(ROOT/'plan.csv'),release=read(OLD/'verified.json')['sha256']))
if __name__=='__main__':verify()
