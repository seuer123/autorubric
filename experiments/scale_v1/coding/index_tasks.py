"""Build a label-free task index from hash-pinned public issue metadata."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

import pyarrow.parquet as pq

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[2]
PILOT = REPO/'research/coding_pilot'
COLUMNS = ['instance_id','repo','base_commit','problem_statement']
IIDS = re.compile(r'[\w.-]+__[\w.-]+-\d+')
UNSAFE = re.compile(r'\b(vulnerabil\w*|exploit\w*|cyber\w*|adversari\w*|malicious|untrust\w*|securit\w*|authenticator|credential\w*|denial.of.service|attack\w*|injection|sanitiz\w*|deserializ\w*|pickle\w*|remote.code|overflow attack|XSS|SSRF|CVE[-\s]|path traversal|directory traversal|urlopen|permission\w*|sandbox\w*)\b',re.I)
NEUTRAL = re.compile(r'plot|axis|axes|ticks?|labels?|figure|legend|artist|contour|color|colou?r|font|scatter|subplot|image|render|line|matrix|algebra|integr|deriv|polynom|root|prime|domain|symbol|function|equat|factor|tensor|finite|simplif|trigono|sqrt|expr|solve|multipli|minim|series|index|coords?|group|dataset|array|dtype|dimens|quantile|reshape|scale|filter|cluster|regress|classif|predict|metric|sparse|fit|pca|cross.?val|coordinate|frame|spectr|unit|table|column|time|angle|wcs|model|histogram|radian|number|math|vector|output|print|distribut|logistic|bound|precision|quaternion|noise|derivative',re.I)


def read(p):
    return json.loads(p.read_text())


def put(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')


def collect_history():
    found=collections.defaultdict(set)
    for n in ['selection_plan','selection_plan_v2','selection_plan_final','task_manifest','task_manifest_v2','task_manifest_final','candidate_audits_v2','candidate_audits_supplement','schema_audit','official_schema_audit','mirror_comparison']:
        for k in IIDS.findall((PILOT/(n+'.json')).read_text()):
            found[k].add(n)
    for p in (PILOT/'materials/tasks').glob('*.json'):
        found[p.stem].add('historical_task_material')
    for p in [REPO/'experiments/three_domain_20261202/coding/protocol.json',REPO/'experiments/revalidation_20261117/coding_inputs/manifest.json']:
        for k in IIDS.findall(p.read_text()):
            found[k].add(str(p.relative_to(REPO)))
    found['sympy__sympy-19954'].add('December 2 prior manual title review')
    return {k:sorted(v) for k,v in found.items()}


def similarity_keys(task):
    text=task['problem_statement'].lower()
    title=re.sub(r'\W+',' ',text.splitlines()[0]).strip()
    words=re.findall(r'[a-z]+|\d+',text)
    shingles={tuple(words[i:i+5]) for i in range(len(words)-4)}
    references=set(re.findall(r'https?://github\.com/'+re.escape(task['repo'].lower())+r'/issues/(\d+)',text))
    return title,shingles,references


def overlaps(a,b):
    ta,sa,ra=a;tb,sb,rb=b
    return (ta==tb and len(ta)>12) or bool(ra&rb) or bool(sa and sb and len(sa&sb)/len(sa|sb)>=0.55)


def build(parquet):
    prior=collect_history()
    protocol=read(BASE/'protocol.json')
    source=read(PILOT/'task_manifest_final.json')
    assert hashlib.sha256(parquet.read_bytes()).hexdigest()==source['source_sha256']
    samples=pq.read_table(parquet,columns=COLUMNS).to_pylist()
    catalog=collections.defaultdict(dict)
    for r in read(PILOT/'official_catalog.json')['files']:
        catalog[r['instance_id']][r['model']]=r
    seen=[(x['instance_id'],similarity_keys(x),x['repo']) for x in samples if x['instance_id'] in prior]
    eligible=collections.defaultdict(list); excluded=[]
    for x in sorted(samples,key=lambda t:t['instance_id']):
        iid=x['instance_id']; repo=x['repo']; issue=x['problem_statement'];title=issue.strip().splitlines()[0]
        if repo not in protocol['repo_order']:
            reason='repository outside positive scope'
        elif iid in prior:
            reason='previously read or experimental'
        elif UNSAFE.search(issue) or not NEUTRAL.search(title):
            reason='outside positive ordinary scope or scope exclusion'
        else:
            keys=similarity_keys(x)
            dupe=next((id_ for id_,key,r in seen if r==repo and overlaps(keys,key)),None)
            if dupe:
                reason='overlapping issue text/title/link with '+dupe
            else:
                roles={role:sorted([catalog[iid][m] for m in labels if m in catalog[iid] and catalog[iid][m]['native_bytes']<=2_000_000],key=lambda r:(r['native_bytes'],r['model'])) for role,labels in protocol['role_order'].items()}
                if len(roles['support'])>=3 and len(roles['query'])>=2:
                    weight=sum(r['native_bytes'] for r in roles['support'][:3]+roles['query'][:2])
                    seen.append((iid,keys,repo))
                    eligible[repo].append(dict(task_id=iid,repo=repo,title=title,weight=weight,roles=roles,
                                               base_commit=x['base_commit'],issue_sha256=hashlib.sha256(issue.encode()).hexdigest()))
                    continue
                reason='insufficient distinct indexed runs within size cap'
        excluded.append(dict(task_id=iid,reason=reason))
    for g in eligible.values():
        g.sort(key=lambda t:(t['weight'],t['task_id']))
    ranking=[v[i] for i in range(max(map(len,eligible.values()))) for repo in protocol['repo_order'] if i<len(v:=eligible[repo])]
    out={'source':{k:source[k] for k in ['dataset','revision','source_url','source_sha256']},'columns_decoded':COLUMNS,'catalog_rows':sum(map(len,catalog.values())),'source_task_count':len(samples),'history':prior,'exclusions':excluded,'ranked':ranking}
    put(BASE/'candidate_index.json',out)
    return ranking


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('parquet',type=Path)
    for item in build(parser.parse_args().parquet)[:22]:
        print(item['task_id'],item['title'][:180])
