"""Join held-out IDs to upstream WebArena template metadata without exposing answers."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parent
REVISION = 'bb6e4c623e73b5b5ce3caeef82e00d3853de8189'
URL = f'https://raw.githubusercontent.com/web-arena-x/webarena/{REVISION}/config_files/test.raw.json'


def read(name):
    return json.loads((ROOT/name).read_bytes())


def normalize(s):
    return ' '.join(re.findall(r"[a-z0-9]+",s.lower()))


def main():
    dev = set(read('development.json')['tasks'])
    historical = set(read('protocol.json')['historical_ids'])
    exclusions = {'webarena.370','webarena.578'}
    reserve = set(read('reserved_test.json')['candidate_ids'])
    seen = dev | historical | exclusions
    if seen & reserve:
        raise ValueError('Held-out IDs intersect development history')
    request = urllib.request.Request(URL,headers={'User-Agent':'thesis-template-audit'})
    with urllib.request.urlopen(request,timeout=45) as response:
        raw = response.read()
    records = json.loads(raw)
    ids = {}
    matches = {}
    for cfg in records:
        task = 'webarena.'+str(cfg['task_id'])
        if task not in seen | reserve:
            continue
        if task in ids:
            raise ValueError('Duplicate task ID')
        # For held-out IDs only the template and site identifiers are accessed.
        ids[task] = (cfg['intent_template_id'], tuple(sorted(cfg['sites'])))
        if task in dev:
            target = read(f'generation/{task}.json')['objective']
            matches[task] = normalize(target) == normalize(cfg['intent'])
    if set(ids) != seen | reserve or not all(matches.values()):
        raise ValueError(f'Identifier crosswalk unverifiable; matched development goals: {matches}')
    seen_templates = {ids[t][0] for t in seen}
    unseen = [t for t in sorted(reserve) if ids[t][0] not in seen_templates]
    templates = Counter(ids[t][0] for t in unseen)
    summary = {'official_test_candidates':len(reserve),'distinct_previously_unseen_templates':len(templates),
        'candidates_in_previously_unseen_templates':len(unseen),'candidates_sharing_development_template':len(reserve)-len(unseen),
        'matched_development_goals':sum(matches.values()),'previously_viewed_or_excluded_ids':len(seen)}
    manifest = {'official_revision':REVISION,'official_url':URL,'raw_sha256':hashlib.sha256(raw).hexdigest(),
        'projected_fields':['task_id','intent_template_id','sites'],'checked_development_goals':matches,
        'summary':summary,'seen_ids':sorted(seen),'candidates':[
             {'id':t,'template_id':ids[t][0],'sites':ids[t][1],'template_seen':ids[t][0] in seen_templates} for t in sorted(reserve)],
        'scope':'Original WebArena template identifiers, additionally validated by matching all ten observed development intents. Similar higher-level workflows can span distinct template IDs. Candidate execution completeness and independent references require further screening.'}
    path = ROOT/'template_audit.json'
    data = (json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
    if path.exists() and path.read_bytes()!=data:
        raise ValueError('Existing template audit differs')
    path.write_bytes(data)
    print(json.dumps(summary))


if __name__=='__main__':
    main()
