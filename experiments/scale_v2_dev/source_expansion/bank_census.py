"""Census of replayable bank trajectory identities and action *types*, without reading rewards."""
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

from audit_banking import BASE, ORIGIN, P, Document, Reader, list_objects, record, sha, simple, unpack

MAX_BYTES=90*1024**2
TAG_COMMIT='fc0055dc4e0a316c3f83133267fbd6faaa770992'
TOOL_URL=f'https://raw.githubusercontent.com/sierra-research/tau2-bench/{TAG_COMMIT}/src/tau2/domains/banking_knowledge/tools.py'
NET_TIMEOUT=25


def keep(path, value):
    raw=(json.dumps(value,indent=2,ensure_ascii=False)+'\n').encode()
    if path.exists():
        if path.read_bytes()!=raw:raise ValueError('Frozen census differs '+str(path))
        return
    temp=path.with_suffix('.tmp')
    temp.write_bytes(raw)
    temp.replace(path)


def release_types():
    with urllib.request.urlopen(TOOL_URL,timeout=NET_TIMEOUT) as f:raw=f.read(512000)
    tree=ast.parse(raw)
    tax={}
    for cls in tree.body:
        if not isinstance(cls,ast.ClassDef):continue
        for fn in cls.body:
            if not isinstance(fn,ast.FunctionDef):continue
            for dec in fn.decorator_list:
                if not isinstance(dec,ast.Call) or not dec.args:continue
                typename=dec.args[0]
                if isinstance(typename,ast.Attribute) and typename.attr in ('READ','WRITE','GENERIC'):
                    tax[fn.name]=typename.attr
    if 'WRITE' not in tax.values() or 'READ' not in tax.values():raise ValueError('Missing published tool taxonomy')
    return sha(raw),tax


def action_profile(doc, tax):
    counts=Counter()
    for span in doc.array(doc.fields()['messages']):
        fields=doc.fields(span[0])
        role=simple(doc,fields,'role')
        if role!='assistant':continue
        calls=fields.get('tool_calls')
        if not calls or doc.raw[calls[0]]!=91:continue
        for call in doc.array(calls):
            item=doc.fields(call[0])
            name=simple(doc,item,'name')
            counts['agent_calls']+=1
            kind=tax.get(name,'UNCLASSIFIED')
            counts['surface_'+kind]+=1
            if name=='call_discoverable_agent_tool':
                # Only the literal method selector can be interpreted. Never decode argument values, text or return data.
                args=item.get('arguments')
                if args and doc.raw[args[0]]==123:
                    params=doc.fields(args[0])
                    target=next((simple(doc,params,k) for k in ('tool_name','name','function_name') if k in params),None)
                    if isinstance(target,str) and target in tax:
                        kind=tax[target]
                        name=target
                    else:kind='UNCLASSIFIED_WRAPPER'
                else:kind='UNCLASSIFIED_WRAPPER'
            counts['resolved_'+kind]+=1
            # Narrow observable business-action proxy. A corresponding call may fail or require no prior confirmation.
            if (kind=='WRITE' and isinstance(name,str) and
                name.startswith(('apply_checking_account_credit_','apply_savings_account_credit_','issue_','submit_interest_discrepancy_report_','apply_cash_back_','apply_statement_credit_','reverse_','waive_','refund_'))):
                counts['business_write_proxy']+=1
    return dict(counts)


def main():
    dest=BASE/'bank_census'
    dest.mkdir(exist_ok=True)
    protocol=dest/'protocol.json'
    keep(protocol,{'source_index_sha256':sha((BASE/'banking_index_projection.json').read_bytes()),'program_sha256':sha(Path(__file__).read_bytes()),
        'role_allocation':'Two distinct agent submissions; trials 0,1 Support and 2 Query. Trial 3 is not searched for an alternative.',
        'selection':'Ordered hash(channel-bank-census|task_id), examine all complete six-file sets within byte cap; do not skip an oversized prefix member.',
        'raw_transfer_ceiling_bytes':MAX_BYTES,'access':'Source bytes held transiently. Persist URL, content/visible hash, structural counts and anonymous action-type histograms. Reward, task answers and references never decoded. No sample selected using outcomes.',
        'classification':'The v1.0.1 public tag is a release-matched proxy, not proof that its tools match the unavailable exact submission commit. Business write proxy is a narrow predeclared subset of registered WRITE names; no judgment of policy violation or reference availability.'})
    proj=json.loads((BASE/'banking_index_projection.json').read_bytes())
    taxsha,tax=release_types()
    net=Reader(None)
    maps=[list_objects(net,s) for s in proj['sources']]
    tasks=sorted([r for r in proj['rows'] if r['indexed_4S_2Q']],key=lambda r:sha(('channel-bank-census|'+r['task_id']).encode()))
    planned=[];size=net.total
    for task in tasks:
        slots=[]
        for pos,run in enumerate(task['six_indexed_uuid']):
            source=pos//3; url,n=maps[source][run['id']]
            slots.append((proj['sources'][source],dict(run,object_source=ORIGIN+'/'+url,object_bytes=n)))
        if size+sum(i['object_bytes'] for _,i in slots)>MAX_BYTES:break
        planned+=slots
        size+=sum(i['object_bytes'] for _,i in slots)
    if not planned:raise ValueError('No task within budget')
    keep(dest/'sample.json',{'scope_sha256':sha(protocol.read_bytes()),'admitted_task_ids':[r['task_id'] for r in tasks[:len(planned)//6]],
         'object_count':len(planned),'listed_transfer_bytes':size,'tool_release_sha256':taxsha,'release_tool_schema':TOOL_URL})
    (dest/'receipts').mkdir(exist_ok=True)
    def visit(pair):
        sub,i=pair
        output=dest/'receipts'/(i['id']+'.json')
        if output.exists():return json.loads(output.read_bytes())
        raw=net.get(i['object_source'])
        if len(raw)!=i['object_bytes']:raise ValueError('Source object changed size')
        class Local:
            def get(self,url,cache_name):
                if url!=i['object_source']:raise ValueError('Unexpected object fetch')
                return raw
        evidence=record(Local(),sub,i)
        evidence['action_types']=action_profile(Document(unpack(raw)),tax)
        keep(output,evidence)
        return evidence
    with ThreadPoolExecutor(max_workers=8) as pool: receipts=list(pool.map(visit,planned))
    rows=[]
    for t in tasks[:len(planned)//6]:
        items=[r for r in receipts if r['task_id']==t['task_id']]
        good=len(items)==6 and all(len({r[k] for r in items})==6 for k in ('record_id','native_sha256','visible_sequence_sha256'))
        structure=all(all(r['visible_message_counts'].get(k,0) for k in ('assistant','user','tool')) and
              r['tool_call_count'] and r['terminal'] in ('user_stop','agent_stop') for r in items)
        qs=[r for r in items if r['role']=='Query']
        rows.append({'task_id':t['task_id'],'distinct_full_observable_runs':good,'complete_interactions':bool(structure),
             'all_roles_present':sum(r['role']=='Support' for r in items)==4 and len(qs)==2,
             'query_with_agent_business_write_proxy':sum(bool(r['action_types'].get('business_write_proxy')) for r in qs),
             'query_with_surface_write':sum(bool(r['action_types'].get('surface_WRITE')) for r in qs),
             'distinct_visible_fingerprints':len({r['visible_sequence_sha256'] for r in items})})
    valid=[r for r in rows if all(r[k] for k in ('distinct_full_observable_runs','complete_interactions','all_roles_present'))]
    summary={'index_task_count':len(tasks),'actual_task_count':len(rows),'downloaded_simulations':len(receipts),'structurally_4S2Q_eligible':len(valid),
        'eligible_with_a_query_business_write_proxy':sum(bool(r['query_with_agent_business_write_proxy']) for r in valid),
        'eligible_with_a_query_surface_write':sum(bool(r['query_with_surface_write']) for r in valid),'eligible_query_count':2*len(valid),
        'source_object_bytes':sum(r['native_bytes'] for r in receipts),'rows':rows,
        'receipts_sha256':{r['record_id']:sha((dest/'receipts'/(r['record_id']+'.json')).read_bytes()) for r in receipts},
        'scientific_scope':'The complete six-object structure is verified only for the count shown. Counts are not independent families, confirmation obligations, rule-breaking, or gold-labelled test tasks.'}
    keep(dest/'results.json',summary)
    print({k:v for k,v in summary.items() if k not in ('rows','receipts_sha256','scientific_scope')},flush=True)

if __name__=='__main__':main()
