"""Separate role views correcting only account-grounded aliases in explicit address and self-introduction."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
from pathlib import Path
import gzip,json,re,sys
from identity import PERSON,repair_text
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT))
from build import load_source,Document,scalar,Mask,ENDPOINTS,canonical
from freeze import read,dump,sha,INV,h

def public_customer_lookup(data):
    if not isinstance(data,dict):return None
    key=data.get('customer_id');name=data.get('full_name') or data.get('name')
    if not name and data.get('first_name') and data.get('last_name'):name=data['first_name']+' '+data['last_name']
    return (key,name)if isinstance(key,str)and isinstance(name,str)and name.strip()else None

def observed_registry(row,task_alias):
    assert row['role']=='support'
    receipt=read(INV/'receipts'/(row['source_run_id']+'.json'))
    slot={'object_source':row['source_url'],'id':row['source_run_id'],'object_bytes':row['native_bytes']}
    assert receipt['role']=='Support' and receipt['trial']==row['trial'] in (0,1)
    raw,tries=load_source(slot,receipt)
    body=gzip.decompress(raw)if raw.startswith(b'\x1f\x8b')else raw;doc=Document(body);top=doc.fields()
    assert scalar(doc,top,'id')==row['source_run_id']
    pending=set();observed=defaultdict(set);m=Mask(task_alias)
    for span in doc.array(top['messages']):
        f=doc.fields(span[0]);role=scalar(doc,f,'role')
        if role=='assistant'and f.get('tool_calls') and doc.raw[f['tool_calls'][0]]==91:
            for call in doc.array(f['tool_calls']):
                cf=doc.fields(call[0])
                if scalar(doc,cf,'name')=='get_customer_by_phone':pending.add(scalar(doc,cf,'id'))
        if role=='tool'and scalar(doc,f,'id')in pending:
            identity=public_customer_lookup(json.loads(scalar(doc,f,'content')))
            if identity:
                key,name=identity
                for val in {name,*name.split()}:observed[m.alias(key)].add(m.alias(val,'person'))
    return {'projected_stable_id_to_name_forms':{k:sorted(v)for k,v in observed.items()},'fetch_attempts':tries,'source_bytes':len(raw),'source_sha256':row['source_record_sha256']}

def canonical_id(task,stable_id):return '[customer-name-'+h((task+'|'+stable_id).encode())[:10]+']'
def structured_result(e,stable_to_name):
    if e.get('role')!='tool' or e.get('tool')!='get_customer_by_phone':return e.get('result')
    data=json.loads(e['result']);cid=data.get('customer_id')
    if cid not in stable_to_name:return e['result']
    canonical,aliases=stable_to_name[cid];found=False
    for k in ('full_name','name','first_name','last_name'):
        if data.get(k)in aliases:data[k]=canonical;found=True
    if not found:return e['result']
    return json.dumps(data,ensure_ascii=False) # preserve structured values; source text may have different JSON spacing

def project(tr,records,task):
    stable={key:(canonical_id(task,key),set(variants))for key,variants in records.items()}
    reg={entity:variants for entity,variants in stable.values()}
    out=[];stats=Counter()
    for e in tr['events']:
        new=dict(e)
        if e.get('text'):
            new['text']=repair_text(e['text'],e['role'],reg)
            if e['text']!=new['text']:stats[e['role']+'_changed_address_or_self_reference']+=1
        if e.get('role')=='tool' and e.get('tool')=='get_customer_by_phone':
            new['result']=structured_result(e,stable)
            if e['result']!=new['result']:
                left=json.loads(e['result']);right=json.loads(new['result'])
                assert all(left[k]==right[k]for k in left if k not in ('full_name','name','first_name','last_name'))
                stats['changed_structured_customer_names']+=1
        assert {k:v for k,v in e.items()if k not in ('result','text')}=={k:v for k,v in new.items()if k not in ('result','text')}
        out.append(new)
    return {'trajectory_id':tr['trajectory_id'],'events':out},stats

def packetfile(path,obj):
    p=HERE/path;p.parent.mkdir(parents=True,exist_ok=True);dump(p,obj)
    return {'path':path,'bytes':p.stat().st_size,'sha256':sha(p)}
def main():
    mat=read(ROOT/'materials.lock.json')
    for f,d in mat['files'].items():assert sha(ROOT/f)==d
    qrows={o['query']:o for o in read(ROOT/'reference_sensitivity/name_provenance.json')['rows']}
    src=read(ROOT/'source_roles.json')['rows'];support=[o for o in src if o['role']=='support'];ss=HERE/'support_source_registry.json'
    if not ss.exists():
        with ThreadPoolExecutor(max_workers=5)as ex:
            result=list(ex.map(lambda r:observed_registry(r,r['task_alias']),support))
        dump(ss,{'rows':[{'task':r['task_alias'],'ordinal':r['ordinal'],**v}for r,v in zip(support,result)],'uses_query_inputs':False})
    sm={(r['task'],r['ordinal']):r for r in read(ss)['rows']}
    files={};roster=[];summary={k:Counter()for k in ('support','query')};lin=[]
    for t in read(ROOT/'role_index.json')['tasks']:
        task=t['task_alias'];f=t['generation'];g=read(ROOT/f['path']);pool=[]
        for i,tr in enumerate(g['support_pool'],1):
            row=sm[task,i];ntr,stats=project(tr,row['projected_stable_id_to_name_forms'],task)
            pool.append(ntr);summary['support'].update(stats)
            lin.append({'task':task,'role':'support','ordinal':i,'native_sha':row['source_sha256'],'projected_original':h(canonical(tr)),'replacement_trace':h(canonical(ntr))})
        opening=t['generation_objective_source']['event'];objective=next(e['text']for e in pool[0]['events']if e['id']==opening)
        nf=packetfile(f['path'],{**g,'objective':objective,'support_pool':pool});files[nf['path']]=nf['sha256'];refs=[]
        for slot in t['reference']:
            r=read(ROOT/slot['path']);tr=r['query'];sup=qrows[slot['blind_query_alias']]
            assert sup['verified_one_stable_customer_in_public_lookup'] and sup['task']==task
            possible=set()
            for e in tr['events']:
                if e.get('role')=='tool' and e.get('tool')=='get_customer_by_phone':
                    parsed=json.loads(e['result']);cid=parsed.get('customer_id')
                    if cid:possible.add(cid)
            assert len(possible)==1
            registry={next(iter(possible)):sup['aliases_derived_from_same_customer_name_only']}
            ntr,stats=project(tr,registry,task);summary['query'].update(stats)
            nr=packetfile(slot['path'],{**r,'query':ntr});files[nr['path']]=nr['sha256'];refs.append({**slot,**nr})
            lin.append({'task':task,'role':'query','ordinal':slot['ordinal'],'native_sha':sup['source_sha256'],'projected_original':h(canonical(tr)),'replacement_trace':h(canonical(ntr))})
        roster.append({**t,'generation':nf,'reference':refs})
    idx=packetfile('role_index.json',{'tasks':roster,'omitted_tasks':[]});files[idx['path']]=idx['sha256']
    assert len(lin)==72
    meta=packetfile('repair_audit.json',{'purpose':'Independent versioned role projection for future work; used in no prior prediction or reader assessment.',
             'changed_fields':{k:dict(v)for k,v in summary.items()},'source_lookup_support_records':48,'existing_query_source_audit_records':24,'role_source_registry_separation':True,
             'sources':lin,'limitations':'Only source-attested declared account names plus explicit customer self-introductions/agent vocatives are canonicalized. A separate customer, ambiguous name, ungrounded mention, object holder reference, or unmatched format is preserved. No inference of the identity of unnamed people. Only text/verified structured customer names may change; source objects, tool actor/operation/arguments and policy remain fixed.'})
    files[meta['path']]=meta['sha256']
    deps=[ROOT/'queue.lock.json',ROOT/'materials.lock.json',ROOT/'reference_sensitivity/name_provenance.json',ss,Path(__file__).resolve(),HERE/'identity.py',HERE/'test_identity.py',HERE/'plan.json']
    dump(HERE/'materials.lock.json',{'stage':'isolated-role-materials-v2-verified-identity-forms','files':files,'sources':{str(p.relative_to(ROOT)):sha(p)for p in deps}})
    print('v2 role files',len(files),'changes',{k:dict(v)for k,v in summary.items()},sha(HERE/'materials.lock.json'))
if __name__=='__main__':main()
