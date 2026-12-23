"""Check the released dispatcher's actual selector field on independent Query objects only."""
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import urllib.request
from bank_census import BASE, TOOL_URL, Document, keep, sha, simple, unpack

CENSUS=BASE/'bank_census'
DEST=BASE/'bank_write_probe'
ORDINARY_PREFIXES=('apply_checking_account_credit_','apply_savings_account_credit_','apply_statement_credit_',
    'update_transaction_rewards_','submit_interest_discrepancy_report_','file_credit_card_transaction_dispute_','file_debit_card_transaction_dispute_')


def select_method(doc, call, selector):
    f=doc.fields(call[0])
    name=simple(doc,f,'name')
    if name!='call_discoverable_agent_tool':
        return name,False
    args=f.get('arguments')
    if not args or doc.raw[args[0]]!=123:return None,True
    params=doc.fields(args[0])
    value=simple(doc,params,selector)
    return (value if isinstance(value,str) else None),True


def main():
    DEST.mkdir(exist_ok=True)
    source=urllib.request.urlopen(TOOL_URL,timeout=25).read()
    schema=ast.parse(source)
    cls=next(x for x in schema.body if isinstance(x,ast.ClassDef) and x.name=='KnowledgeTools')
    dispatcher=next(f for f in cls.body if isinstance(f,ast.FunctionDef) and f.name=='call_discoverable_agent_tool')
    selector=dispatcher.args.args[1].arg
    if selector!='agent_tool_name':raise ValueError('Public release dispatcher changed')
    ordinary={f.name for f in cls.body if isinstance(f,ast.FunctionDef) and f.name.startswith(ORDINARY_PREFIXES) and
             any(ast.unparse(d).startswith('is_discoverable_tool(ToolType.WRITE') for d in f.decorator_list)}
    census=json.loads((CENSUS/'results.json').read_bytes())
    eligible={r['task_id'] for r in census['rows'] if r['distinct_full_observable_runs'] and r['complete_interactions'] and r['all_roles_present']}
    qs=[j for f in (CENSUS/'receipts').glob('*.json') if (j:=json.loads(f.read_bytes()))['task_id'] in eligible and j['role']=='Query']
    if sum(q['native_bytes'] for q in qs)>24*1024**2:raise ValueError('Exceeds declared transfer cap')
    keep(DEST/'protocol.json',{'census_sha256':sha((CENSUS/'results.json').read_bytes()),'code_sha256':sha(Path(__file__).read_bytes()),
         'release_source_sha256':sha(source),'selection':'All two Query runs of all structurally eligible tasks; the same source bytes must match prior hashes.',
         'published_dispatcher_selector':selector,'normative_source':TOOL_URL,'narrow_business_write_names':sorted(ordinary),
         'reason':'The first structural census fingerprinted the correct public calls but did not probe this specific wrapper field. A wrapper alone does not establish a business mutation. This follow-up tests a fixed ordinary-business subset of typed WRITE methods without reading other argument values, outcomes or task text.'})
    def check(q):
        req=urllib.request.Request(q['source'],headers={'User-Agent':'thesis-source-verification'})
        with urllib.request.urlopen(req,timeout=35) as resp:raw=resp.read(q['native_bytes']+1)
        if sha(raw)!=q['native_sha256']:raise ValueError('Previously hashed query source changed')
        d=Document(unpack(raw));t=Counter()
        for span in d.array(d.fields()['messages']):
            f=d.fields(span[0])
            if simple(d,f,'role')!='assistant':continue
            calls=f.get('tool_calls')
            if not calls or d.raw[calls[0]]!=91:continue
            for c in d.array(calls):
                name,wrapped=select_method(d,c,selector)
                t['assistant_calls']+=1
                if wrapped:t['wrapper_calls']+=1
                if wrapped and name is None:t['unresolved_wrapper']+=1
                if name in ordinary:t['ordinary_write_proxy_calls']+=1
        return {'task_id':q['task_id'],'id':q['record_id'],'source_sha256':q['native_sha256'],'counts':dict(t)}
    with ThreadPoolExecutor(max_workers=8) as ex:rows=list(ex.map(check,sorted(qs,key=lambda x:x['record_id'])))
    triggers=[r for r in rows if r['counts'].get('ordinary_write_proxy_calls',0)]
    out={'tasks':len(eligible),'query_count':len(qs),'query_with_matching_call':len(triggers),'task_with_matching_query_call':len({r['task_id'] for r in triggers}),
         'bytes_reread':sum(q['native_bytes'] for q in qs),'unresolved_wrapper_calls':sum(r['counts'].get('unresolved_wrapper',0) for r in rows),
         'scope':'Action attempts only. This does not establish successful mutation, a prior-confirmation requirement, factual error, or a suitable per-case reference.',
         'rows':rows}
    keep(DEST/'results.json',out)
    print({k:v for k,v in out.items() if k not in ('rows','scope')})

if __name__=='__main__':main()
