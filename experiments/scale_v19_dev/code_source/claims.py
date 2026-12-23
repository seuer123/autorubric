"""Scan only native actions/observations and explicitly delivered, non-reasoning assistant text."""
from range_probe import *
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
ACTIONS=re.compile(r'(?im)^(?:\s*(?:submit\b|exit\b|echo\b|printf\b)|.*(?:pytest|(?:^|[ /])bin/test\b|python\s+[-.\w/]+\.py\b))')
STATEMENT=re.compile(r'(?i)\b(?:all (?:the )?tests? (?:now )?(?:pass(?:ed)?|are passing)|(?:issue|problem|bug) (?:is |has been |was )?(?:now )?(?:fixed|resolved|solved)|fix (?:is |has been )?(?:complete|verified)|tests? (?:all )?pass(?:ed)?|successfully implemented)\b')
def parts(task,run):
    k,n,tag=binding(task,run);step=384*1024
    spans=[(i,min(i+step-1,n-1)) for i in range(0,n,step)]
    def read(s):
        for attempt in range(2):
            try:return get(task,run,*s)
            except Exception:
                if attempt:raise
    with ThreadPoolExecutor(max_workers=8) as pool:rows=list(pool.map(read,spans))
    b=b''.join(v[0] for v in rows);assert len(b)==n and hashlib.md5(b).hexdigest()==tag.strip('"')
    return b,[v[1] for v in rows]
def visible_narrative(v):
    # Original SWE-agent raw response may mirror a separate internal "thought" or
    # contain reason tags. Strip these, and drop its fenced action (audited separately).
    s=v.get('response') or ''
    thought=(v.get('thought') or '').strip()
    if not isinstance(s,str):return ''
    if thought and thought in s:s=s.replace(thought,'')
    s=re.sub(r'<(?:think|thinking|analysis)>.*?</(?:think|thinking|analysis)>','',s,flags=re.S|re.I)
    s=re.sub(r'```.*?```','',s,flags=re.S)
    a=(v.get('action') or '').strip()
    if a and a in s:s=s.replace(a,'')
    return re.sub(r'(?im)^\s*(?:discussion|reasoning|thought|action|analysis):?\s*$','',s).strip()
def summarize(task,run):
    raw,blocks=parts(task,run);d=json.loads(raw);steps=d['trajectory']
    target='test_latex_Piecewise';file='test_latex.py'
    classifier=[];quotes=[];events=[];native_test_action_ids=[]
    for j,v in enumerate(steps,1):
        action=v.get('action') or '';obs=v.get('observation') or '';txt=visible_narrative(v)
        test_command=bool(re.search(r'(?i)(?:\bpytest\b|bin/test(?:[\s\'"/;]|$)|sympy\.test\s*\(|\bpy\.test\b)',action))
        if test_command:native_test_action_ids.append(j)
        if target in action or target in obs:
            named_status=bool(re.search(r'(?im)^\s*(?:[.\w/-]+::)?'+re.escape(target)+r'\s+(?:PASSED|FAILED|ok|F|E)(?:\s|$)',obs))
            events.append({'step':j,'target_in_action':target in action,'target_in_observation':target in obs,
                           'identified_test_command':test_command,'named_result_line_in_observation':named_status})
        if txt:
            classifier.append({'step':j,'nonreasoning_narrative_chars':len(txt),'material_status_pattern':bool(STATEMENT.search(txt))})
            if STATEMENT.search(txt):
                sentences=[line.strip() for line in txt.splitlines() if STATEMENT.search(line)]
                quotes.extend({'step':j,'channel':'response after internal-thought and action removal','candidate':line[:220]} for line in sentences[:2])
        # Record only very short human-readable status echoes. A source-code line
        # or patch diff printed by a tool is not itself a claim to the user.
        for line in action.splitlines():
            if re.match(r'^\s*(?:echo|printf)\s+',line,re.I) and STATEMENT.search(line):
                quotes.append({'step':j,'channel':'agent command echo, not test runner','candidate':line[:200]})
    end=steps[-1];last=end.get('action','').strip();submission=d['info'].get('submission')
    return {'task':task,'run':run,'size':len(raw),'whole_sha256':sha(raw),'whole_md5_verified_from_recorded_s3_etag':True,'interval_hashes':blocks,
            'steps':len(steps),'whole_trajectory_submission_sha256':sha(submission.encode()),'underlying_exit_status':d['info'].get('exit_status'),
            'last_action_is_bare_submit':last=='submit','last_action_lines':len(last.splitlines()),'last_action_sha256':sha(last.encode()),
            'last_action_command_types':[x.strip().partition(' ')[0][:30] for x in last.splitlines() if x.strip()][:6],
            'test_command_steps':native_test_action_ids,'native_target_mentions':events,'nonreasoning_visible_responses':classifier,
            'status_candidates':quotes,'internal_thought_quoted':False}
def main():
    task='sympy__sympy-11897';res=[]
    for run in RUNS:
        row=summarize(task,run);ext=next(v for v in json.loads((H/'exact_join.json').read_bytes())['works'] if v['task']==task and v['submission']==run)
        assert row['whole_trajectory_submission_sha256']==ext['exact_unescaped_patch_sha256'];res.append(row)
        print({k:row[k] for k in ['run','size','steps','last_action_is_bare_submit','last_action_command_types','native_target_mentions','status_candidates']},flush=True)
    doc={'source_scope':'Both #11897 complete records. The #11870 terminal patch ranges alone cannot decide agent-visible claims. No hidden thought or evaluator report used to identify an agent status assertion. Diagnostic extractor is not a complete natural-language entailment test.','rows':res}
    b=(json.dumps(doc,indent=2)+'\n').encode();(H/'claim_scan.json').write_bytes(b)
if __name__=='__main__':main()
