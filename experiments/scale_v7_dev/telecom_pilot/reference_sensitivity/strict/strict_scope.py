"""Post hoc, grammar- and coverage-guarded removal of courtesy units; no new readings."""
from itertools import combinations
from collections import Counter
from pathlib import Path
import re,json,sys
HERE=Path(__file__).resolve().parent;PARENT=HERE.parents[1];sys.path[:0]=[str(PARENT),str(PARENT/'identity_projection_v2')]
from identity import only_vocative_fragment
import reference_read as rr
from freeze import dump,sha,read
SUBSTANTIVE=re.compile(r"\b(?:found|located|pulled up|confirmed|paid|charged|sent|activated|enabled|restored|resumed|status|has been|is now)\b|\$\s*\d",re.I)
def main():
    rr.verify('reference')
    old={(r['query'],r['endpoint']):r for r in read(rr.OUT/'labels.json')['rows']};rows=[];ct=Counter()
    src=read(PARENT/'reference_sensitivity/name_provenance.json');names={r['query']:set(r['source_witnessed_aliases_by_actor']['assistant'])for r in src['rows']}
    for row in read(rr.OUT/'plan.json')['rows']:
        q=row['alias_query'];mat=read(rr.OUT/'inputs'/row['input']);ev={e['id']:e for e in mat['events']};arrived={};excluded=[];gaps={}
        for role in rr.old.ROLES:
            if not (rr.OUT/role/row['input']).is_file():continue
            readout=rr.old.reading(role,row)
            if not readout:arrived[role]=None;continue
            resp=readout[1];thisg=[]
            for report in resp['R']:
                e=ev[report['id']];kept=[];drop=[]
                for unit in report['units']:
                    fragment=unit['fragment'];a=re.search(r'\[person-[\da-f]{8}\]',fragment)
                    if a and a[0] in names[q] and only_vocative_fragment(e['text'],fragment):
                        excluded.append({'role':role,'event':report['id'],'fragment':fragment,'state':unit['state'],'source_identity_verified':True})
                        ct[unit['state']]+=1;drop.append(unit)
                    else:kept.append(unit)
                if drop and not kept and SUBSTANTIVE.search(e['text']):thisg.append(report['id'])
                report['units']=kept
            states=rr.validate_telecom(mat,resp)
            if thisg and states['R']!='violated':states['R']='unknown'
            gaps[role]=thisg;arrived[role]=(states,resp)
        pairs=[(a,b)for a,b in combinations(arrived,2)if rr.old.match(arrived[a],arrived[b],'R')]
        states={arrived[a][0]['R']for a,b in pairs};assert len(states)<=1
        rows.append({'task':row['alias_task'],'query':q,'endpoint':'R','state':next(iter(states),'unknown'),'original_consensus':old[q,'R']['state'],
                     'resolution':'consensus' if pairs else 'unresolved','reader_states':{k:v[0]['R']if v else None for k,v in arrived.items()},
                     'agreeing_pairs':pairs,'excluded_units':excluded,'uncovered_substantive_turns':gaps})
    result={'rows':rows,'prespecified_before_method_join':True,'posthoc_to_original_labels':True,'removed_unit_counts':dict(ct),'states':dict(Counter(r['state']for r in rows)),
            'selected_assessment':'All previous valid blind inventories, without new model calls. Both source-confirmed identity/vocative use and pure fragment required. If a removed-only speaking turn contains an action/status/charge signal without another assessed unit, the reader cannot establish a full nonviolation; retain unknown. These checks cannot recover unassessed business assertions.'}
    dump(HERE/'filtered_R.json',result)
    paths=[HERE/'plan.json',HERE/'filtered_R.json',Path(__file__).resolve(),PARENT/'identity_projection_v2/identity.py',PARENT/'reference_sensitivity/sensitivity.lock.json',rr.OUT/'reference.lock.json']
    dump(HERE/'sensitivity.lock.json',{'files':{str(p.relative_to(PARENT)):sha(p) for p in paths}})
    print(result['states'],dict(ct),sha(HERE/'sensitivity.lock.json'))
if __name__=='__main__':main()
