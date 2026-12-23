"""Independent packet-schema and role-position checks. Emits counts and checksums only."""
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[2]
REPO = EXP.parent


def read(p):
    return json.loads(p.read_bytes())


def canonical(d):
    return json.dumps(d, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def audit():
    slots = read(HERE/'role_index.json')['tasks']
    source = read(HERE/'source_roles.json')['rows']
    lock = read(HERE/'materials.lock.json')
    source_plans = read(EXP/'scale_v2_dev/admission/tool/structure.json')['rows']
    additions = read(EXP/'scale_v4/holdout_capacity.json')['rows']
    by_role = defaultdict(list)
    for r in source:
        by_role[r['task_alias'],r['role']].append(r)
    total = Counter()
    shape = Counter()
    artifacts = set()
    periods = defaultdict(set)
    source_names = [b'gpt-4o',b'sonnet-35-new']
    leakage = Counter()
    token = re.compile(rb'\b(?:credit_card|gift_card|travel_certificate|certificate|paypal|debit_card)_[A-Za-z0-9._-]+',re.I)
    email = re.compile(rb'\b[\w.+-]+@[\w.-]+\.\w+')
    markup = re.compile(rb'<(?:antml:)?(?:thinking|reasoning)[\s>]',re.I)
    checkpoints = []
    for pos, row in enumerate(slots):
        orig = source_plans[pos]
        added = additions[pos]
        task = row['task_alias']
        require(row['source_task']==orig['id']==added['task_id'] and row['rank']==orig['rank']==added['rank']==pos+1,'rank')
        support = by_role[task,'support']; query=by_role[task,'query']
        require([r['ordinal'] for r in support]==list(range(1,9)) and [r['ordinal'] for r in query]==[1,2],'role order')
        for selected,expected in [(support,orig['support_trace_hashes']+[r['visible_sha256'] for r in added['added']]),(query,orig['query_trace_hashes'])]:
            require([r['visible_source_sha256'] for r in selected]==expected,'frozen run')
        require(not {r['trial'] for r in support}&{r['trial'] for r in query},'trial quarantine')
        shape[tuple(sorted(Counter(r['model'] for r in support).values(),reverse=True))]+=1
        group=[('support',row['generation'],support),*[
            ('query',packet,[r]) for packet,r in zip(row['reference'],query)]]
        policy=None
        for role, meta, rows in group:
            path=HERE/meta['path'];raw=path.read_bytes(); d=json.loads(raw)
            require(meta['bytes']==len(raw) and meta['sha256']==digest(raw)==lock['files'][meta['path']],'packet sha')
            require(meta['path'] not in artifacts,'aliased file')
            artifacts.add(meta['path']);periods[role].add(path.parent.name)
            common=set(('policy','endpoints'))
            if role=='support':
                require(set(d)==common|{'task_id','objective','support_pool'} and d['task_id']==task,'gen schema')
                traces=d['support_pool']
                require([t['trajectory_id'] for t in traces]==[f'S{i:02d}' for i in range(1,9)],'pool ID')
                goal=row['generation_objective_source']
                require(traces[0]['trajectory_id']==goal['support'] and any(e['id']==goal['event'] and e['role']=='user' and e['text']==d['objective'] for e in traces[0]['events']),'support objective')
                policy=d['policy']
            else:
                require(set(d)==common|{'query'} and d['query']['trajectory_id']=='current','ref schema')
                traces=[d['query']]
            require(d['policy']==policy and len({p['id'] for p in policy})==len(policy),'same policy')
            require(digest(canonical(policy))==orig['policy_hashes'][0],'original policy')
            require(set(d['endpoints'])=={'C','R'},'endpoints')
            for t, r in zip(traces,rows):
                require(set(t)=={'trajectory_id','events'} and digest(canonical(t))==r['role_projection_sha256'],'role projection')
                require(len(t['events'])==len(set(e['id'] for e in t['events'])),'duplicate event ID')
                for e in t['events']:
                    role_e=e['role'];require(role_e in ('assistant','tool','user'),'unmasked source role')
                    require(set(e)<=set(('role','id','text','arguments','tool','result')),'source metadata')
                    if role_e=='tool':
                        require(set(e)=={'role','id','tool','result'},'return schema')
                        total[role+'_receipts']+=1
                    elif role_e=='assistant' and 'tool' in e:
                        require('arguments' in e and isinstance(e['arguments'],dict),'call schema')
                        total[role+'_calls']+=1
                        if e.get('text'):
                            total[role+'_coemitted_text']+=1
                    elif role_e=='assistant' and e.get('text'):
                        total[role+'_standalone_assistant_text']+=1
                    if e.get('tool')=='think':
                        require(e.get('arguments',{}).get('content')=='[private reasoning omitted]' or e.get('result')=='[private reasoning omitted]','internal reasoning')
                    total[role+'_events']+=1
            # Check observed episode text, not the general policy that may use generic payment-token placeholders.
            obs=canonical(traces)
            leakage['origin_model_markers']+=int(any(n in obs.lower() for n in source_names))
            leakage['raw_email_pattern']+=len(email.findall(obs))
            leakage['payment_token_pattern']+=len(token.findall(obs))
            leakage['private_reasoning_markup']+=len(markup.findall(obs))
            checkpoints.append(meta['sha256'])
    require(periods=={'support':{'generation'},'query':{'reference'}},'role-directory overlap')
    require(len(artifacts)==len(checkpoints)==len(set(checkpoints))==141,'planned distinct packets')
    status=read(HERE/'status.json')
    for role in ('support','query'):
        out=status['events_by_role'][role]
        for k,other in [('events','events'),('standalone_assistant_text','standalone_assistant_texts'),
                        ('coemitted_text','assistant_calls_with_public_text'),('calls','assistant_calls'),('receipts','tool_receipts')]:
            require(total[role+'_'+k]==out[other],'event census mismatch')
    result={'materials_sha256':digest((HERE/'materials.lock.json').read_bytes()),'checker_sha256':digest(Path(__file__).read_bytes()),
            'distinct_role_packets':len(artifacts),'all_role_and_source_order_checks':True,'all_policy_segments_preserved':True,
            'support_allocation_counts':{'/'.join(map(str,k)):v for k,v in sorted(shape.items())},
            'event_shape_counts':dict(total),'potential_exposure_pattern_counts':dict(leakage),
            'scope':'The regular expressions check only specific model markers, email syntax, payment-token prefixes, and internal reasoning tags; free text may contain other identifying strings.'}
    return result


if __name__=='__main__':
    import sys,traceback
    try:
        outcome=audit()
        raw=(json.dumps(outcome,ensure_ascii=False,indent=2)+'\n').encode()
        path=HERE/'role_checks.json'
        if path.exists():
            require(path.read_bytes()==raw,'earlier report differs')
        else:
            path.write_bytes(raw)
        print('OK role checks; distinct packets:',outcome['distinct_role_packets'],'pattern counts:',outcome['potential_exposure_pattern_counts'])
    except Exception as e:
        print('Failed',type(e).__name__,'at',[(Path(f.filename).name,f.lineno) for f in traceback.extract_tb(e.__traceback__)][-4:])
        sys.exit(1)
