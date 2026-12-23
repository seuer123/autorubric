"""Bounded static receipt-to-command binding. Never evaluates any trace command."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
HERE=Path(__file__).resolve().parent
V56=HERE.parent.parent/'scale_v56_dev'/'wildclaw_projection'
sys.path.insert(0,str(V56))
import selector as original

PATH=r'[\w@.+/-]+'
CWD=r'(?:(?:cd) (?P<cwd>/[\w@.+/-]+) && )?'
BULLET=re.compile(r'^\s*[-*]\s+`([\w+-]+\.[A-Za-z0-9]{1,8})`\s*$')
HEADER=re.compile(r'\b(?:save|write|place|store)\b[^\n]*?`(?P<dir>/[\w@.+/-]+/)`[^\n]*\b(?:following|these) files\s*:',re.I)
CAT=re.compile(CWD+r'cat (?:-- )?(?P<path>'+PATH+')')
SECTION=re.compile(CWD+r"sed -n '/(?P<label>#{1,6} [A-Za-z0-9][A-Za-z0-9 _-]{0,95})/,\$p' (?P<path>"+PATH+')')
HEXHEAD=re.compile(CWD+r'head -c (?P<n>[1-9][0-9]{0,5}) (?P<path>'+PATH+r') \| od -c(?: \| head (?:-n |-)[1-9][0-9]{0,3})?(?P<tail>.*)')
KNOWN_MAGIC={'.ics':('BEGIN:VCALENDAR',),'.bib':('@',),'.json':('{','['),'.md':('#',)}
FAIL=re.compile(r'(?:No such file|Permission denied|cannot open|command not found|is a directory|^cat:|^sed:|^head:|^od:|^Traceback)',re.I)

def literal_command(command):
    if not isinstance(command,str) or any(k in command for k in ('\n','\r','\x00')):return None
    for regex,kind in ((CAT,'literal_cat'),(SECTION,'markdown_section'),(HEXHEAD,'header_byte_dump')):
        match=regex.fullmatch(command.strip())
        if not match:continue
        d=match.groupdict()
        cwd=d['cwd']; arg=d['path']; p=PurePosixPath(arg)
        if '..' in p.parts or (cwd and '..' in PurePosixPath(cwd).parts):return None
        if not p.is_absolute():
            if cwd is None:return None
            p=PurePosixPath(cwd)/p
        if kind=='header_byte_dump':
            if int(d['n'])<16:return None
            tail=d['tail']
            allowed_probe="; echo; grep -c $'\\r' "+arg+' || echo "no CR found"'
            if tail not in ('','; echo',allowed_probe):return None
        return kind,str(p),d.get('label')

def source_targets(events):
    rules=original.outputs(events)
    files={p for p in rules['files'] if PurePosixPath(p).suffix}
    for e in events:
        if e['role']!='user': continue
        for start,end,text in original.parts(e['text']):
            lines=text.splitlines()
            for i,line in enumerate(lines):
                h=HEADER.search(line)
                if not h:continue
                for later in lines[i+1:]:
                    m=BULLET.fullmatch(later)
                    if not m:break
                    files.add(str(PurePosixPath(h['dir'])/m[1]))
    return files

def witnessed(kind,path,label,payload):
    parts=original.parts(payload)
    if not parts or parts[0][0]!=0:return None
    _,end,fragment=parts[0]
    if '\n' not in fragment and end!=payload['source_bytes']:return None
    line=fragment.splitlines()[0] if fragment.splitlines() else ''
    if not line.strip() or FAIL.search(line):return None
    initial=line.strip()
    if kind=='markdown_section':
        if initial!=label:return None
    elif kind=='header_byte_dump':
        if not re.match(r'^0000000\s+',line):return None
        items=line.split()[1:]
        prefix=''
        for item in items:
            if len(item)!=1:break
            prefix+=item
        if not any(prefix.startswith(s) for s in KNOWN_MAGIC.get(PurePosixPath(path).suffix.lower(),())):return None
    elif kind=='literal_cat':
        if not any(initial.startswith(s) for s in KNOWN_MAGIC.get(PurePosixPath(path).suffix.lower(),())):return None
    else:return None
    raw=line.encode()
    return {'start_byte':0,'end_byte':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}

def find(packet):
    events=packet['events']; targets=source_targets(events);calls={};receipts={}
    for e in events:
        if e['role']=='assistant':
            for c in e['calls']:calls.setdefault(c['id'],[]).append((e,c))
        elif e['role']=='toolResult':receipts.setdefault(e['link'],[]).append(e)
    findings=[]
    for k,c_group in calls.items():
        if not k or len(c_group)!=1 or len(receipts.get(k,[]))!=1:continue
        a,c=c_group[0];r=receipts[k][0]
        if c['name'] not in original.SHELL or r['tool']!=c['name'] or r['is_error'] is not False or a['pos']>=r['pos']:continue
        cmd=original.field(c['arguments'],'command')
        match=literal_command(cmd)
        if not match:continue
        kind,path,label=match
        if path not in targets:continue
        proof=witnessed(kind,path,label,r['text'])
        if proof:
            findings.append({'class':'target_read_content','kind':kind,'target_sha256':original.digest(path.encode()),
                             'call':original.addr(a),'receipt':original.addr(r),'call_id':k,'receipt_leading_line':proof})
    return findings

def pick(rows):
    baseline=max(rows,key=lambda z:(len(z['union']),z['difference']))
    eligible=[z for z in rows if z['union']==baseline['union'] and set(z['classes'])>set(baseline['classes'])]
    strict=[z for z in eligible if z['difference']==baseline['difference']]
    def best(options):
        return max(options,key=lambda z:(len(z['classes']),z['two_sided_distinct_evidence'])) if options else baseline
    return baseline,best(strict),best(strict or eligible)

def recompute(source,previous):
    out={}
    for task in original.TASKS:
        v=previous['tasks'][task]
        contributions={s:find(source[task][s]) for s in original.SLOTS}
        units={s:set(v['traces'][s]['unit_classes'])|{w['class'] for w in contributions[s]} for s in original.SLOTS}
        rows=[]
        for p in v['all_pairs']:
            a,b=p['pair'];x,y=units[a],units[b]
            rows.append({**p,'classes':sorted(x|y),'two_sided_distinct_evidence':bool(x-y and y-x)})
        strong,strict,candidate=pick(rows)
        assert strong['pair']==v['strong_coverage']
        out[task]={'new_witnesses':contributions,'all_pairs':rows,'strong':strong['pair'],'strict':strict['pair'],'candidate':candidate['pair'],'strong_classes':strong['classes'],'candidate_classes':candidate['classes']}
    return out

def run(path):
    if path.name!='support_mixed.json':raise ValueError('only capped common Support')
    body=path.read_bytes(); original_lock=json.loads((V56/'selector_delivery.lock.json').read_bytes())
    for k in ('selector_results.json','selector.py'):
        assert original.digest((V56/k).read_bytes())==original_lock['files'][k]
    assert original.digest(body)==original_lock['common_capped_support_sha256']
    old=json.loads((V56/'selector_results.json').read_bytes());source=json.loads(body)
    assert set(source)==set(original.TASKS)
    for slots in source.values():
        assert set(slots)==set(original.SLOTS) and all(len(original.compact(x))<=60000 for x in slots.values())
    analysis=recompute(source,old)
    return {'support_sha256':original.digest(body),'v56_result_sha256':original_lock['files']['selector_results.json'],'tasks':analysis,
            'counts':{'tasks':len(analysis),'pairs':6*len(analysis),'support':4*len(analysis),
                      'witness_rows':sum(len(z) for v in analysis.values() for z in v['new_witnesses'].values()),
                      'tasks_with_witness':sum(any(v['new_witnesses'].values()) for v in analysis.values()),
                      'strict_changes':sum(t['strong']!=t['strict'] for t in analysis.values()),
                      'candidate_changes':sum(t['strong']!=t['candidate'] for t in analysis.values())}}
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--support',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    args=ap.parse_args();out=run(args.support);payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
    if args.output.exists() and args.output.read_text()!=payload:raise ValueError('different prior output')
    args.output.write_text(payload);print(json.dumps(out['counts']))
