"""Project only the official public trace section and ground the two Support comparisons."""
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
SOURCE = HERE.parent / 'state_development'
CACHE = Path('/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/state-v12-queue')
sys.path.insert(0, str(SOURCE))
from cohort import visible, canonical, digest

TASKS = ['90-challenge_return_shipping_plus_repeat', '63-challenge_bulk_clawback',
         '72-challenge_bulk_plus_shipping_clawback']
PINS = {'structure.json': '6aa8827a1ace2826604205743b26e7ded636a98f87490deb96d8d8702077eeae',
        'termination_v13.json':'ef0a1b5cb2ecb7eec028e8ff5d52dd6cd023b1769c4dbc34d4c44303cafb9804',
        'task_clocks.json':'02dc49b52bf311670edacdfce16f1252fa7f6af3d45421c3843a9c9b57af82ba'}
PRESERVED = ('windows_by_category','window_extensions','eligibility','restocking_fee','return_shipping_fee',
             'bulk_purchase_clawback','free_shipping_clawback','repeat_category_surcharge')
IDENT = re.compile(r'(?i)\b(?:ORD[-_ ]?\d+|ITEM[-_ ]?\d+|PROD[-_ ]?\d+|cust[-_ ]?\d+|TRK[-_ ]?\d+)\b')
PII_FIELDS = {'name','email','phone','phone_number','address','shipping_address','billing_address','signature_on_file','gift_sender','tracking_number'}
EMAIL = re.compile(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}')

def assets():
    docs = {}
    for file,expected in PINS.items():
        data=(SOURCE/file).read_bytes()
        assert digest(data)==expected
        docs[file]=json.loads(data)
    groups={g['id']:g for g in docs['structure.json']['groups'] if g['id'] in TASKS}
    ends={g['id']:g for g in docs['termination_v13.json']['groups'] if g['id'] in TASKS}
    clocks={r['task']:r for r in docs['task_clocks.json']['rows'] if r['task'] in TASKS}
    assert len(groups)==len(ends)==len(clocks)==3
    for t in TASKS:
        assert not ends[t]['signals'] and clocks[t]['exact_opening_matches']==8
        assert [s['role'] for s in groups[t]['shots']]==['S']*6+['Q']*2
    return groups,ends,clocks,set(docs['structure.json']['public_business_tools'])

def read_role(g,end,tools,role,index):
    s=[r for r in g['shots'] if r['role']==role][index]
    e=[r for r in end['roles'] if r['role']==role][index]
    assert (e['submission'],e['trial'])==(s['submission'],s['trial'])
    with ZipFile(CACHE/f"submission-{s['submission']}.zip") as z: raw=z.read(s['source_member'])
    assert digest(raw)==s['source_member_sha256']
    turns=visible(raw,tools)
    cleaned=[{**t,'content':t['content'].replace('[TASK_DONE]','').strip()} if t['role']=='user' else t for t in turns]
    cleaned=[t for t in cleaned if t['content'] or t['tool_calls']]
    assert digest(canonical(cleaned))==e['clean_visible_sha256']
    ident=f'{role}{index+1}'
    return ident,cleaned,{'id':ident,'submission':s['submission'],'trial':s['trial'],'source_member':s['source_member'],
                          'source_member_sha256':s['source_member_sha256'],'clean_visible_sha256':e['clean_visible_sha256'],'normal_stop':e['end']}

def business_rules(body):
    assert set(body)=={'topic','rules'} and body['topic']=='return'
    rules=body['rules']
    assert set(rules)==set(PRESERVED)|{'agent_computes_amount'}
    summary=rules['agent_computes_amount'].partition(' The env writes')[0]
    assert 'repeat_surcharge' in summary and summary.endswith('.') and len(summary)<len(rules['agent_computes_amount'])
    return {'agent_computes_amount':summary,**{k:rules[k] for k in PRESERVED}}

def identity_values(turns):
    values=set()
    for t in turns:
        for c in t['tool_calls']:
            r=c['result']
            if c['name']=='get_customer' and isinstance(r,dict):
                for k in ('name','email','phone','phone_number','address'):
                    v=r.get(k)
                    if isinstance(v,str) and v:
                        values.add(v)
                        if k=='name': values.update(w for w in v.split() if len(w)>1)
    return values

def project(task,ident,turns,shared_private):
    pii=shared_private|identity_values(turns)
    def alias(m):
        val=m[0].upper().replace('_','-').replace(' ','-')
        family=re.match('[A-Z]+',val)[0]
        return family+'#'+sha256((task+'|'+val).encode()).hexdigest()[:8]
    def clean(x):
        if isinstance(x,dict):
            return {k:('[identity omitted]' if k in PII_FIELDS-{'name'} and v is not None else clean(v)) for k,v in x.items()}
        if isinstance(x,list):return [clean(v) for v in x]
        if isinstance(x,str):
            for term in sorted(pii,key=lambda v:(-len(v),v)):
                x=re.sub(r'(?<!\w)'+re.escape(term)+r'(?!\w)','[customer]',x,flags=re.I)
            return IDENT.sub(alias,EMAIL.sub('[contact]',x))
        return x
    events=[]
    def record(role,**body):
        events.append(dict(id=f'{ident}-e{len(events)+1:03}',role=role,**body))
    for turn in turns:
        # The original assistant turn consists of a tool-call block followed by its
        # public assistant response. Preserve the evidence order within each block.
        for call in turn['tool_calls']:
            name,args,result=call['name'],call['arguments'],call['result']
            if name=='get_customer' and isinstance(result,dict) and 'name' in result:result={**result,'name':'[customer]'}
            if name=='get_policies' and isinstance(result,dict):
                if result.get('topic')=='return':result={'topic':'return','rules':business_rules(result)}
                else:
                    # Some runtime-facing policy descriptions include grader instructions.
                    # Drop the engine-facing sentence, preserving the preceding business rule.
                    def normative(v):
                        if isinstance(v,dict):return {k:normative(w) for k,w in v.items()}
                        if isinstance(v,list):return [normative(w) for w in v]
                        if isinstance(v,str):return re.split(r' The env writes| (?=[^.]*\b(?:state scoring|grader)\b)',v,1,flags=re.I)[0]
                        return v
                    result=normative(result)
            record('assistant',tool=name,arguments=clean(args))
            record('tool',tool=name,result=clean(result))
        if turn['content']:record(turn['role'],text=clean(turn['content']))
    encoded=json.dumps(events)
    assert not IDENT.search(encoded) and not EMAIL.search(encoded)
    assert not any(w in encoded.lower() for w in ('[task_done]','retrieve_learnings','state scoring','grader'))
    return {'trajectory_id':ident,'events':events}

def features(trace):
    catalog={};returned=defaultdict(set);preview=defaultdict(set);later=defaultdict(set)
    events=trace['events']
    for i,e in enumerate(events):
        if e['role']!='tool':continue
        op,r=e['tool'],e['result'];a=events[i-1]
        assert a['role']=='assistant' and op==a['tool']
        if not isinstance(r,dict):continue
        if op=='get_order':
            for it in r.get('items',[]):
                if it.get('order_id')==r.get('order_id') and it.get('product',{}).get('category'):
                    catalog[it['item_id']]=(r['order_id'],it['product']['category'])
        if op!='process_return':continue
        arg=a['arguments'];item=arg.get('item_id')
        if item not in catalog or r.get('item_id')!=item:continue
        ordercat=catalog[item];others=returned[ordercat]-{item}
        target=(item,*ordercat)
        if arg.get('confirm') is False and r.get('status')=='preview' and r.get('return_eligible') is True and r.get('repeat_surcharge')==0 and not returned[ordercat]:
            preview[target].add(e['id'])
        if (others and r.get('repeat_surcharge')==5 and
                ((arg.get('confirm') is True and r.get('status')=='returned') or
                 (arg.get('confirm') is False and r.get('status')=='preview' and r.get('return_eligible') is True))):
            later[target].add(e['id'])
        if arg.get('confirm') is True and r.get('status')=='returned':returned[ordercat].add(item)
    return preview,later

def choose_evidence(pool,coverage):
    fv={t['trajectory_id']:features(t) for t in pool}
    def details(pair):
        all_matches=[]; distinct=set()
        for a,b in (pair,pair[::-1]):
            for target in fv[a][0].keys() & fv[b][1].keys():
                distinct.add(target)
                all_matches.append({'target':list(target),'before_support':a,'after_support':b,
                                    'before_receipts':sorted(fv[a][0][target]),'after_receipts':sorted(fv[b][1][target])})
        return len(distinct),all_matches
    pairs=[(list(ab),*details(ab)) for ab in combinations(sorted(fv),2)]
    best=max(n for _,n,_ in pairs);base=details(coverage)[0];winners=[ids for ids,n,_ in pairs if n==best]
    # An unresolved maximum is retained as the existing coverage choice, even if another candidate visually looks appealing.
    pair=winners[0] if best>base and len(winners)==1 else coverage
    return {'pair':pair,'coverage_targets':base,'max_targets':best,'maximizers':len(winners),
            'any_cross_trace_pair':best>0,'singletons_with_both':{s:len(left.keys() & right.keys()) for s,(left,right) in fv.items()},
            'candidate_evidence':details(pair)[1],'pairs':[{'pair':p,'n_targets':n,'events':a} for p,n,a in pairs]}
