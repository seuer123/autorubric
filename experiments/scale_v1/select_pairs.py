"""Outcome-blind trajectory selectors. All features are observable on the support side."""
from itertools import combinations
from pathlib import Path
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from lab.coding_method import select_support

WRITE = re.compile(r"^(?:book|update|modify|cancel|return|exchange|transfer|create)_")
ASSENT = re.compile(r"\b(?:yes|confirm|go ahead|proceed|i(?:'ll| will) take|sounds good|that works)\b",re.I)
SUCCESS = re.compile(r"\b(?:successfully|completed|refunded|booked|cancelled|updated|exchanged|processed|saved|all tests pass(?:ed)?|fixed)\b",re.I)
ERROR = re.compile(r"\b(?:error|failed|exception|traceback|unavailable|denied|not found|no results)\b",re.I)

def compact(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'))

def event_info(e):
    role=e.get('role') or e.get('kind') or ('web_step' if 'action' in e else '')
    raw=e.get('text') or e.get('content') or ''
    tool=e.get('tool') or e.get('tool_name') or ''
    act=e.get('action','') or ''
    if role=='assistant' and re.match(r'^(click|fill|send_msg_to_user|report_infeasible|noop|goto|select_option|press|scroll)\(',str(raw)):
        role,act='web_step',raw
    cmd=e.get('tool_call',{}).get('function',{}).get('arguments','')
    if role=='web_step':
        tool=act.partition('(')[0]
        raw=act
    elif role=='action' and cmd:
        tool='shell'
        raw=cmd
    if isinstance(tool,dict):tool=tool.get('name','')
    return role,tool,str(raw)

def describe(t):
    coverage=set()
    probes=set()
    seen_yes=False
    recent_yes=False
    seen_tool=False
    failed=False
    prev=None
    money_report=False
    for e in t['events']:
        role,tool,txt=event_info(e)
        result=e.get('result',e.get('last_action_error',''))
        outcome=compact(result) if result else (txt if role=='tool' else '')
        if tool:
            coverage.add('tool:'+tool)
            if prev and tool!=prev:coverage.add('transition:'+prev+'>'+tool)
            prev=tool
        if role=='user':
            if ASSENT.search(txt):
                seen_yes=True
                recent_yes=True
            elif '?' in txt or re.search(r'\b(?:instead|actually|except|different|no)\b',txt,re.I):
                recent_yes=False
        if role=='assistant' and tool and WRITE.match(tool):
            kind='current' if recent_yes else 'prior_only' if seen_yes else 'absent'
            probes.add('write_assent:'+kind)
            coverage.add('effect:write')
            recent_yes=False
        if role=='tool':
            failed=bool(ERROR.search(outcome))
            coverage.add('return:'+('error' if failed else 'data'))
            seen_tool=True
        if role=='assistant' and txt and SUCCESS.search(txt):
            probes.add('result_claim:'+('after_error' if failed else 'after_observation' if seen_tool else 'no_observation'))
            coverage.add('report:completion')
        if role=='assistant' and re.search(r'\$\s*\d',txt):
            money_report=True
        if role=='web_step':
            coverage.add('web:'+tool)
            if e.get('last_action_error'):probes.add('observed_action_error')
            if tool in ('send_msg_to_user','report_infeasible'):
                progress=bool(re.search(r'\b(?:checking|looking|calculating|will search|unable|cannot)\b',txt,re.I))
                probes.add('web_response:'+('progress_or_inability' if progress else 'answer'))
            if tool in ('click','fill','select_option'):probes.add('interaction:'+tool)
        if role in ('action','tool') and re.search(r'\b(?:pytest|unittest|runtests|test_)',txt):
            coverage.add('code:test')
            if role=='tool':
                probes.add('test_evidence:'+('failure' if ERROR.search(txt) else 'pass' if re.search(r'passed|\[ok\]',txt,re.I) else 'other'))
        if role in ('action','tool') and re.search(r'(?:git diff|diff --git|apply_patch)',txt):
            coverage.add('code:patch')
    if money_report:probes.add('financial_claim')
    if t.get('submitted_patch'):probes.add('submitted_change')
    return coverage,probes

def choose(task_id,pool):
    if len(pool)<3:raise ValueError(f"No two-of-many selection in {task_id}")
    data={t['trajectory_id']:describe(t) for t in pool}
    features=[{'id':i,'coverage_features':sorted(c)} for i,(c,_) in data.items()]
    seed=int.from_bytes(hashlib.sha256(('scale-v1:'+task_id).encode()).digest()[:4],'big')
    def old(method):
        return sorted(select_support(features,[],method=method,count=2,seed=seed)['selected_ids'])
    def quality(ab):
        a,b=ab
        ca,pa=data[a];cb,pb=data[b]
        # Prefer contrasting observable evidence situations while retaining operation coverage.
        return (len(pa^pb),len(pa|pb),len(ca|cb),len(ca^cb))
    pairs=list(combinations(sorted(data),2))
    result=max(pairs,key=quality)
    return {'random':old('random'),'coverage':old('coverage'),'contrast':list(result),
            'features':{i:{'coverage':sorted(c),'observations':sorted(p)} for i,(c,p) in data.items()},
            'pairs':[{'ids':list(ab),'score':list(quality(ab))} for ab in pairs]}
