"""Source-only estimates of repeated policy references without using any Query run."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import re
import time
import urllib.request
from bank_census import BASE, Document, keep, sha, simple, unpack

CENSUS=BASE/'bank_census'
BANK=BASE.parent/'bank_next_dev'
DEST=BASE/'bank_support_families'


def components(sets, threshold):
    components=[]
    for t,items in sets.items():
        if not items:continue
        matches=[]
        for g in components:
            if any(len(items & sets[u])/len(items | sets[u])>=threshold for u in g):
                matches.append(g)
        new={t}
        for g in matches:
            new.update(g);components.remove(g)
        components.append(new)
    return sorted([sorted(g) for g in components])


def main():
    DEST.mkdir(exist_ok=True)
    (DEST/'receipts').mkdir(exist_ok=True)
    census=json.loads((CENSUS/'results.json').read_bytes())
    examined={row['task_id'] for row in json.loads((BANK/'acquisition.json').read_bytes())['ranked_candidates_examined']}
    tasks={row['task_id'] for row in census['rows'] if row['distinct_full_observable_runs'] and row['complete_interactions'] and row['all_roles_present'] and row['task_id'] not in examined}
    files=json.loads((BANK/'retrieval/corpus_manifest.json').read_bytes())['files']
    paths={Path(f['path']).stem.encode():f['sha256'] for f in files if f['scope']=='routine_candidate'}
    pattern=re.compile(rb'(?<![A-Za-z0-9_-])(?:'+b'|'.join(re.escape(w) for w in sorted(paths,key=len,reverse=True))+rb')(?![A-Za-z0-9_-])')
    cfg={'script_sha256':sha(Path(__file__).read_bytes()),'census_sha256':sha((CENSUS/'results.json').read_bytes()),
         'corpus_manifest_sha256':sha((BANK/'retrieval/corpus_manifest.json').read_bytes()),'examined_development_ids':sorted(examined),
         'sources':'Remaining structurally eligible IDs, all four Support runs only. Read explicit ordinary-KB IDs inside assistant tool-call arguments as byte tokens. Do not execute or display calls; retain counts and public document hashes only.',
         'group':'Per-task set = documents mentioned in at least 2 of 4 different Support runs, dropping documents mentioned in over 40% of candidate tasks. Exact signatures and Jaccard-connected components at .5, .75, 1 are sensitivity measures; default .5. Empty sets are unclassified.',
         'cost_cap_bytes':36*1024**2}
    keep(DEST/'protocol.json',cfg)
    slots=[r for path in (CENSUS/'receipts').glob('*.json') if (r:=json.loads(path.read_bytes()))['role']=='Support' and r['task_id'] in tasks]
    if len(slots)!=4*len(tasks) or sum(r['native_bytes'] for r in slots)>cfg['cost_cap_bytes']:raise ValueError('Unplanned support grid/size')
    def audit(r):
        out=DEST/'receipts'/(r['record_id']+'.json')
        if out.exists():return json.loads(out.read_bytes())
        for attempt in range(3):
            try:
                with urllib.request.urlopen(r['source'],timeout=35) as res:raw=res.read(r['native_bytes']+1)
                break
            except OSError:
                if attempt==2:raise
                time.sleep(attempt+1)
        if sha(raw)!=r['native_sha256']:raise ValueError('Original object changed')
        d=Document(unpack(raw));found=set()
        for s in d.array(d.fields()['messages']):
            f=d.fields(s[0]);calls=f.get('tool_calls')
            if simple(d,f,'role')!='assistant' or not calls or d.raw[calls[0]]!=91:continue
            for call in d.array(calls):
                field=d.fields(call[0]).get('arguments')
                if field:found.update(paths[w] for w in pattern.findall(d.raw[field[0]:field[1]]))
        row={'task_id':r['task_id'],'record_id':r['record_id'],'native_sha256':r['native_sha256'],'mentioned_doc_hashes':sorted(found)}
        keep(out,row)
        return row
    with ThreadPoolExecutor(max_workers=8) as ex:records=list(ex.map(audit,slots))
    sets={}
    for t in sorted(tasks):
        tally=Counter(w for r in records if r['task_id']==t for w in r['mentioned_doc_hashes'])
        sets[t]={w for w,n in tally.items() if n>=2}
    df=Counter(w for group in sets.values() for w in group)
    common={w for w,n in df.items() if n>len(tasks)*.4}
    sets={t:s-common for t,s in sets.items()}
    counts={}
    for threshold in (.5,.75,1.0):
        groups=components(sets,threshold)
        counts[str(threshold)]={'groups':len(groups),'largest_size':max(map(len,groups),default=0),'group_members':groups}
    result={'remaining_candidate_tasks':len(tasks),'support_slots_verified':len(records),'excluded_seen_or_screened':len(examined),
        'tasks_with_shared_access_proxy':sum(bool(x) for x in sets.values()),'unclassified':sum(not x for x in sets.values()),
        'common_document_hashes_filtered':len(common),'components':counts,'source_bytes':sum(r['native_bytes'] for r in slots),
        'method_limits':'Public KB document IDs explicitly included in a historical tool argument do not prove the file opened, the policy applied, a semantic family match, or an independent reference. Similar tasks may use different documents. Never substitute these group counts for an effective formal sample size.'}
    keep(DEST/'results.json',result);print('remaining',len(tasks),'classified',result['tasks_with_shared_access_proxy'],'components',{k:v['groups'] for k,v in counts.items()})

if __name__=='__main__':main()
