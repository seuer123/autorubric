"""Diagnose courtesy aliases, retaining every frozen decision and all original blind read records."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from collections import Counter
from pathlib import Path
import gzip,json,re,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import reference_read as rr
from build import load_source,Document,scalar,Mask,uid
from freeze import read,dump,sha,INV
PARENT=HERE.parent
SALUTE=re.compile(r'^(?:(?:thanks|thank you|hello|hi)\s*[,! ]\s*)?\[person-[0-9a-f]{8}\][.!]?$' ,re.I)
PERSON=re.compile(r'\[person-[0-9a-f]{8}\]')
def raw_names(pair):
    row,q=pair;slot={'object_source':row['source_url'],'id':row['source_run_id'],'object_bytes':row['native_bytes']}
    receipt=read(INV/'receipts'/(slot['id']+'.json'));assert receipt['role']=='Query' and receipt['trial']==2
    raw,tries=load_source(slot,receipt)
    body=gzip.decompress(raw) if raw.startswith(b'\x1f\x8b') else raw
    assert len(body)<3*2**20
    d=Document(body);fs=d.fields();assert scalar(d,fs,'task_id')==q['source_task']
    m=Mask(q['task_alias']);pending=set();native=set();stable={};pos=None
    texts={}
    for idx,span in enumerate(d.array(fs['messages'])):
        f=d.fields(span[0]);role=scalar(d,f,'role');c=scalar(d,f,'content')
        if role in ('assistant','user') and c:texts[idx]=(role,c)
        if role=='assistant'and f.get('tool_calls') and d.raw[f['tool_calls'][0]]==91:
            for call in d.array(f['tool_calls']):
                cf=d.fields(call[0])
                if scalar(d,cf,'name')=='get_customer_by_phone':pending.add(scalar(d,cf,'id'))
        if role=='tool' and scalar(d,f,'id') in pending:
            data=json.loads(c)
            key=data.get('customer_id');n=data.get('full_name')or data.get('name')
            if not isinstance(n,str) and data.get('first_name') and data.get('last_name'):n=data['first_name']+' '+data['last_name']
            assert isinstance(n,str)and isinstance(key,str) and n.strip() and n.isascii()
            same={n,*n.split()};stable.setdefault(key,set()).update(same);native.update(same);pos=idx
    assert len(stable)==1 and len(native)>=2
    aliases={m.alias(n,'person'):n for n in native}
    tr=read(PARENT/'reference'/(q['alias_query']+'.json'))['query']['events']
    witnessed=Counter();seen_by_actor={'assistant':set(),'user':set()};allpairs=0
    for e in tr:
        if e.get('role') not in ('assistant','user') or not e.get('text'):continue
        role,native_text=texts[e['source_position']];assert role==e['role']
        for alias in set(PERSON.findall(e['text'])):
            if alias not in aliases:continue
            needle=aliases[alias]
            if re.search(r'(?<![a-zA-Z])'+re.escape(needle)+r'(?![a-zA-Z])',native_text,re.I):
                seen_by_actor[role].add(alias);witnessed[role]+=1
    return {'query':q['alias_query'],'task':q['task_alias'],'source_sha256':row['source_record_sha256'],'source_bytes':len(raw),'fetch_attempts':tries,
            'verified_one_stable_customer_in_public_lookup':True,'public_lookup_native_position':pos,
            'aliases_derived_from_same_customer_name_only':sorted(aliases),'source_witnessed_aliases_by_actor':{k:sorted(v)for k,v in seen_by_actor.items()},
            'source_witnessed_alias_turn_counts':dict(witnessed)}
def provenance():
    tuples=[]
    tasks=read(PARENT/'role_index.json')['tasks'];grid=read(PARENT/'source_roles.json')['rows']
    for t in tasks:
        for slot in t['reference']:
            r=next(r for r in grid if r['task_alias']==t['task_alias']and r['ordinal']==slot['ordinal'] and r['role']=='query')
            tuples.append((r,{'source_task':t['source_task'],'task_alias':t['task_alias'],'alias_query':slot['blind_query_alias']}))
    with ThreadPoolExecutor(max_workers=5)as ex:rows=list(ex.map(raw_names,tuples))
    dump(HERE/'name_provenance.json',{'scope':'Same stable simulated customer, within each of the 24 Query files only. Names, address and native IDs withheld. Only observed textual variants with a structured lookup are mapped. No role views edited.','rows':rows})
def main():
    if not (HERE/'name_provenance.json').exists():provenance()
    rr.verify('reference');old={(r['query'],r['endpoint']):r for r in read(rr.OUT/'labels.json')['rows']}
    names={r['query']:r for r in read(HERE/'name_provenance.json')['rows']};removed=Counter();rows=[];seen_bad=set();matched_bad=set()
    for row in read(rr.OUT/'plan.json')['rows']:
        q=row['alias_query'];material=read(rr.OUT/'inputs'/row['input']);arrived={};excluded=[]
        for role in rr.old.ROLES:
            if not (rr.OUT/role/row['input']).is_file():continue
            orig=rr.old.reading(role,row)
            if orig is None:arrived[role]=None;continue
            response=orig[1]
            for r in response['R']:
                keep=[]
                for unit in r['units']:
                    if SALUTE.fullmatch(unit['fragment'].strip()):
                        removed[unit['state']]+=1
                        alias=PERSON.search(unit['fragment'])[0]
                        belongs=alias in names[q]['source_witnessed_aliases_by_actor']['assistant']
                        excluded.append({'role':role,'event':r['id'],'fragment':unit['fragment'],'state':unit['state'],'same_source_customer_alias_witnessed':belongs})
                        if unit['state']=='violated':
                            seen_bad.add(q)
                            if belongs:matched_bad.add(q)
                    else:keep.append(unit)
                r['units']=keep
            arrived[role]=(rr.validate_telecom(material,response),response)
        pairs=[(a,b)for a,b in combinations(arrived,2)if rr.old.match(arrived[a],arrived[b],'R')]
        sv={arrived[a][0]['R']for a,b in pairs};assert len(sv)<=1
        rows.append({'task':row['alias_task'],'query':q,'endpoint':'R','state':next(iter(sv),'unknown'),'original_consensus':old[q,'R']['state'],
                     'resolution':'consensus' if pairs else 'unresolved','reader_states':{k:v[0]['R']if v else None for k,v in arrived.items()},
                     'agreeing_pairs':pairs,'excluded_units':excluded})
    out={'scope':'Post hoc narrow scope sensitivity only; no re-grading, new model or method predictions. Hold all case entities, actions, amounts, statuses and non-courtesy allegations in the original response inventories.',
         'rows':rows,'removed_unit_counts':dict(removed),'queries_with_a_reader_courtesy_violation':len(seen_bad),
         'queries_with_courtesy_violation_and_matching_public_source_name_form':len(matched_bad),'sensitivity_states':dict(Counter(r['state']for r in rows)),
         'original_states':dict(Counter(r['original_consensus']for r in rows))}
    dump(HERE/'filtered_R.json',out)
    paths=[HERE/'plan.json',HERE/'name_provenance.json',HERE/'filtered_R.json',Path(__file__).resolve(),PARENT/'materials.lock.json',rr.OUT/'reference.lock.json',PARENT/'trace_checks/trace_checks.lock.json']
    dump(HERE/'sensitivity.lock.json',{'files':{str(p.relative_to(PARENT)):sha(p) for p in paths}});print(out['sensitivity_states'],len(seen_bad),len(matched_bad),out['removed_unit_counts'])
if __name__=='__main__':main()
