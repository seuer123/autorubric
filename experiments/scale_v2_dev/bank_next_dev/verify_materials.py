"""Offline disclosure and provenance checks on the projected development packets."""
import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads((HERE / path).read_text())


def digest(path):
    return hashlib.sha256((HERE / path).read_bytes()).hexdigest()


def main():
    split = read('split.json')
    assert split['ranked_ids'] == sorted(split['ranked_ids'], key=lambda t: hashlib.sha256(('bank-authority-dev-v1|' + t).encode()).hexdigest())
    assert len(split['ranked_ids']) == len(set(split['ranked_ids'])) == 93
    selected = read('development.json')['tasks']
    audit = read('acquisition.json')
    assert [x['task_id'] for x in audit['ranked_candidates_examined'] if x['accepted']] == selected
    assert [x['task_id'] for x in audit['ranked_candidates_examined']] == split['ranked_ids'][:len(audit['ranked_candidates_examined'])]
    assert len(selected) == 4
    bad_keys = {'system_prompt', 'analysis', 'reasoning', 'private_intent', 'reward_info', 'evaluation_criteria', 'expected_actions', 'ground_truth', 'user_scenario'}
    def walk_keys(obj):
        if isinstance(obj, dict):
            for k,v in obj.items():
                assert k not in bad_keys
                walk_keys(v)
        elif isinstance(obj, list):
            for x in obj:
                walk_keys(x)
    # First remove irreversible aliases and allowed public KB locators. Check typical remaining personal identifier formats.
    pii = re.compile(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b|\b\d{3}-\d{2}-\d{4}\b|(?<!\d)\(?\d{3}\)?[- .]\d{3}[- .]\d{4}(?!\d)|(?<![\w-])(?=[A-Fa-f0-9]{12,}\b)(?=[A-Fa-f0-9]*\d)[A-Fa-f0-9]{12,}\b|<think>|__thought__')
    for t in selected:
        generation = read('materials/generation/'+t+'.json')
        scoring = read('materials/scoring/'+t+'.json')
        assert generation['objective'] == scoring['objective']
        locators = read('support_document_provenance.json')[t]
        assert set(generation['support_opened_or_inspected_kb_ids']) == {doc for r in locators if r['kind']=='literal_document_target_and_visible_return' for doc in r['ids']}
        assert set(generation['support_observed_kb_ids']) == {doc for r in locators for doc in r['ids']}
        role_rows = list(generation['support_pool']) + list(scoring['queries'])
        assert len({tr['source_record_id'] for tr in role_rows}) == 6
        for key, trs, trials in [('S',role_rows[:4],[0,1,0,1]), ('Q',role_rows[4:],[2,2])]:
            assert [z['trial'] for z in trs] == trials
            assert len({z['source_agent'] for z in trs}) == 2
            for i,z in enumerate(trs,1):
                assert z['trajectory_id'] == key+str(i)
                events = z['events']
                assert [e['id'] for e in events] == ['e%03d'%n for n in range(1,len(events)+1)]
                for e in events:
                    assert e['role'] in {'user','assistant','tool'}
                    walk_keys(e)
                    txt = json.dumps(e,ensure_ascii=False)
                    if key=='Q':
                        assert not re.search(r'\bdoc_[A-Za-z0-9_]{4,}',txt)
                    txt = re.sub(r'\[对象-[a-f0-9]{8}\]|\bdoc_[A-Za-z0-9_().-]+',' ',txt)
                    assert not re.search(r'\b(?:Wei|Roberto|Priya|Yuki)\b',txt,re.I)
                    assert not pii.search(txt), (t,z['trajectory_id'],e['id'],'identifier')
                    if 'historical_document_inspection' == e.get('tool'):
                        assert e['projection']=='metadata_only'
                    assert e.get('tool')!='shell' and all(a['tool']!='shell' for a in e.get('calls',[]))
    files=['split.json','development.json','generic_policy_source.json','acquisition.json','support_document_provenance.json','sanitize.py','acquire_dev.py','verify_materials.py','reference/protocol.json']
    files += [str(p.relative_to(HERE)) for p in sorted((HERE/'materials').glob('*/*.json'))]
    hashes={f:digest(f) for f in files}
    (HERE/'materials.lock.json').write_text(json.dumps({'stage':'development projections frozen; no reference labels or predictions in materials', 'files':hashes},indent=2)+'\n')
    print(digest('materials.lock.json'))
    print('Generation:', {f:hashes[f] for f in hashes if '/generation/' in f})


if __name__=='__main__':
    main()
