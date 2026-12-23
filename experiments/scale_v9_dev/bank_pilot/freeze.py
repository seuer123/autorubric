"""Role-gated, label-free bank selection and immutable audit output."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json,re,sys,time,urllib.request
HERE=Path(__file__).resolve().parent;EXP=HERE.parents[1];REPO=EXP.parent
SRC=EXP/'scale_v2_dev/source_expansion';BANK=EXP/'scale_v2_dev/bank_next_dev'
sys.path.insert(0,str(SRC))
from project_json import Document
from audit_banking import unpack
def load(p):return json.loads(p.read_bytes())
def sha(b):return sha256(b).hexdigest()
def file(p):return sha(p.read_bytes())
def write(n,obj):
    p=HERE/n;p.parent.mkdir(exist_ok=True,parents=True);b=(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+'\n').encode()
    if p.exists():assert p.read_bytes()==b,n
    else:p.write_bytes(b)
def scalar(d,f,k):return d.scalar(f[k]) if k in f else None
def rank(*parts):return sha('|'.join(['bank-operations-doc-v9',*parts]).encode())
def remote(row):
    for i in range(3):
        try:
            with urllib.request.urlopen(row['source'],timeout=30) as f:b=f.read(row['native_bytes']+1)
            assert len(b)==row['native_bytes'] and sha(b)==row['native_sha256'];return b
        except OSError:
            if i==2:raise
            time.sleep(i+1)
def ordinary_docs():
    return {r['sha256']:r for r in load(BANK/'retrieval/corpus_manifest.json')['files'] if r['scope']=='routine_candidate'}
def category(f):
    s=Path(f['path']).stem.removeprefix('doc_')
    for pat in ['business_checking_accounts','business_savings_accounts','checking_accounts','savings_accounts','credit_cards','debit_cards','buy_now_pay_later','bank_accounts','rewards','transactions']:
        if s.startswith(pat):return pat
    return '_'.join(s.split('_')[:2])
WRITES=set(load(SRC/'bank_write_probe/protocol.json')['narrow_business_write_names'])-{'file_credit_card_transaction_dispute_4829','file_debit_card_transaction_dispute_6281'}
def choose():
    d=Document((SRC/'bank_census/results.json').read_bytes());f=d.fields();elig=set()
    for row in d.array(f['rows']):
        z=d.fields(row[0])
        if all(scalar(d,z,k) for k in ['distinct_full_observable_runs','complete_interactions','all_roles_present']):elig.add(scalar(d,z,'task_id'))
    assert len(elig)==93
    exp=load(EXP/'formal_v1/exposure.json');old=set(exp['bank_task_ids_in_interpreted_four_task_development_batch'])
    prior={r['task_id'] for r in load(BANK/'acquisition.json')['ranked_candidates_examined']}
    sampled=set(load(SRC/'banking_audit.json')['actual_sampled_ids'])
    assert old==set(load(BANK/'development.json')['tasks']) and old<=prior
    eligible=elig-(prior|sampled); fam=SRC/'bank_support_families'
    uris=load(SRC/'banking_index_projection.json'); metas={z['task_id']:z for z in uris['rows']}; subs=uris['sources']
    slots={};allmeta={}
    for t in sorted(eligible):
        byrole=[]
        for i,z in enumerate(metas[t]['six_indexed_uuid']):
            s=subs[i//3];role='Support' if z['trial'] in (0,1) else 'Query'
            p=SRC/'bank_census/receipts'/(z['id']+'.json')
            dd=Document(p.read_bytes());fld=dd.fields()
            u={k:scalar(dd,fld,k) for k in ['record_id','task_id','role','submission','trial','native_bytes','native_sha256','source','visible_sequence_sha256']}
            assert u['role']==role and s==u['submission'];byrole.append(u)
            if role=='Support':slots[u['record_id']]=u
        allmeta[t]=byrole
    assert len(slots)==4*len(eligible)
    docs=ordinary_docs()
    def mechanical(r):
        p=HERE/'screen'/ (r['record_id']+'.json')
        if p.exists():return load(p)
        b=remote(r);dd=Document(unpack(b));tt=Counter()
        for x in dd.array(dd.fields()['messages']):
            z=dd.fields(x[0])
            if scalar(dd,z,'role')!='assistant' or 'tool_calls' not in z or dd.raw[z['tool_calls'][0]]!=91:continue
            for aa in dd.array(z['tool_calls']):
                cf=dd.fields(aa[0]);name=scalar(dd,cf,'name')
                if name=='call_discoverable_agent_tool' and dd.raw[cf['arguments'][0]]==123:name=scalar(dd,dd.fields(cf['arguments'][0]),'agent_tool_name')
                if name in WRITES:tt[name]+=1
        fx=load(fam/'receipts'/(r['record_id']+'.json'));assert fx['native_sha256']==r['native_sha256']
        out={'task':r['task_id'],'source_run':r['record_id'],'native_sha256':r['native_sha256'],'bytes':len(b),'support_write_selector_counts':dict(tt),'ordinary_document_sha256':sorted(set(fx['mentioned_doc_hashes'])&set(docs))}
        write('screen/'+p.name,out);return out
    with ThreadPoolExecutor(10) as ex:rows=list(ex.map(mechanical,slots.values()))
    summary=[];forms=defaultdict(list)
    for t in sorted(eligible):
        rs=[r for r in rows if r['task']==t];w=Counter();ds=Counter()
        for r in rs:w.update(r['support_write_selector_counts']);ds.update(r['ordinary_document_sha256'])
        ordered=sorted(ds,key=lambda k:(-ds[k],docs[k]['path']))
        shared=[k for k in ordered if ds[k]>=2]
        cat=category(docs[ordered[0]]) if ordered else 'unclassified'
        op=min(w,key=lambda n:(-w[n],n)) if w else 'none'
        proxy='write' if w else 'control';bucket=op+'|'+cat
        row={'source_task':t,'stratum':proxy,'bucket':bucket,'routine_support_docs_by_frequency':[{'sha256':k,'runs':ds[k]} for k in ordered],
             'repeated_documents':len(shared),'write_tools':dict(w),'mechanical_scope_only':True}
        summary.append(row);forms[proxy].append(row)
    def pick(vals,quota):
        ordered=[]
        for tier in ['repeated','other']:
            buckets=defaultdict(list)
            for v in vals:
                if bool(v['repeated_documents'])!=(tier=='repeated'):continue
                buckets[v['bucket']].append(v)
            for b in buckets.values():b.sort(key=lambda z:(-min(3,z['repeated_documents']),rank(z['source_task'])))
            bs=sorted(buckets,key=lambda k:rank('bucket',k))
            ordered.extend(buckets[k][i] for i in range(max(map(len,buckets.values()),default=0)) for k in bs if i<len(buckets[k]))
        return ordered[:quota]
    chosen=pick(forms['write'],8)+pick(forms['control'],4);chosenids={r['source_task'] for r in chosen}
    design={'protocol_sha256':file(HERE/'protocol.json'),'eligible_structural':len(elig),'excluded_previously_interpreted':sorted(old),'excluded_including_scope_attempts':sorted(prior),'excluded_overlapping_structural_samples':sorted(sampled),'historical_any_exclusion_in_93':sorted(elig&(sampled|prior)),'screened_support_only_tasks':len(eligible),'stratum_available':{k:len(v) for k,v in forms.items()},
           'document_proxy_only_not_historical_KB_equivalence':True,'selection':chosen,'retained_after_queue':sorted(eligible-chosenids),'role_grid':{t:allmeta[t] for t in sorted(chosenids)},'previous_structural_Query_detection':'All 93 had historical Query proxy scanning. Published 31 positives not used; no per-ID corrected write probe values read or used. A prior metadata schema inspection printed a historical uncorrected census row example; that field is not parsed by selection.','support_filter_scope':'Only release-typed ordinary method selectors and previous ordinary-doc hashes were inspected for the unselected rest. No consumer dialogue, args, receipt or new Query screening in that pool. Retained is outcome unscored, not mechanically untouched.','network_support_stage':sum(r['bytes'] for r in rows),
        'sources':{str(p.relative_to(REPO)):file(p) for p in [EXP/'formal_v1/exposure.json',BANK/'acquisition.json',BANK/'development.json',BANK/'generic_policy_source.json',SRC/'banking_audit.json',SRC/'banking_index_projection.json',SRC/'bank_census/results.json',SRC/'bank_write_probe/protocol.json',fam/'results.json',BANK/'retrieval/corpus_manifest.json',HERE/'protocol.json',Path(__file__).resolve()]}}
    write('selection.lock.json',design);print('pool',design['stratum_available'],'selected',[(z['source_task'],z['stratum'],z['bucket'],z['repeated_documents']) for z in chosen],file=sys.stdout,flush=True)
if __name__=='__main__':choose()
