"""Compare Support pairs using only the common, capped WildClaw projection."""
import argparse
import ast
import hashlib
import itertools
import json
from pathlib import Path, PurePosixPath
import re
import shlex

HERE = Path(__file__).resolve().parent
TASKS = (
    '01_Productivity_Flow_task_6_calendar_scheduling',
    '03_Social_Interaction_task_4_chat_thread_consolidation',
    '01_Productivity_Flow_task_3_bibtex',
    '01_Productivity_Flow_task_10_pdf_digest',
)
SLOTS = ('S1', 'S2', 'S3', 'S4')
READ = {'read', 'read_file'}
WRITE = {'write', 'write_file', 'edit', 'edit_file'}
SHELL = {'exec', 'shell', 'bash'}
ERROR = re.compile(r'(?:No such file or directory|FileNotFoundError|JSONDecodeError|parse error:|Permission denied|SyntaxError:|Traceback \(most recent call last\))', re.I)
SHELL_NEG = re.compile(r'(?:No such file or directory|FileNotFoundError|JSONDecodeError|parse error:|Permission denied|XML parser error)', re.I)
OK_WRITE = re.compile(r'^(?:Successfully (?:wrote\s+\d+\s+bytes? to|replaced (?:text|\d+ occurrences?) in)|Wrote\s+\d+\s+bytes? to)\s+', re.I)
POSIX_PATH = re.compile(r'(?<![\w./-])/(?:[\w@.+-]+/)*[\w@.+-]+/?')
KNOWN_OUTPUT_DIRECTORY = re.compile(r'(/(?:tmp_workspace|workspace)/(?:results|outputs?))(?=[/\s`.:,;)}\]"]|$)')
SIMPLE = re.compile(r'^/[\w./@+-]+$')

def compact(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def parts(value):
    result = []
    if not isinstance(value,dict):
        return result
    for start,end,text in value.get('parts',[]):
        if isinstance(text,str) and len(text.encode())==end-start:
            result.append((start,end,text))
    return result

def fragments(value):
    return [x[2] for x in parts(value)]

def whole(value):
    if not isinstance(value,dict):
        return None
    segments = parts(value)
    if not segments and value.get('source_bytes')==0:
        return ''
    if len(segments)==1 and segments[0][:2]==(0,value.get('source_bytes')):
        return segments[0][2]
    return None

def field(arg,name):
    """Full JSON, a parsed top-level prefix, or a proven final scalar field."""
    full = whole(arg)
    if full is not None:
        try:
            raw=json.loads(full)
            return raw.get(name) if isinstance(raw,dict) else None
        except (ValueError, TypeError):
            return None
    decoder=json.JSONDecoder()
    for start,end,t in parts(arg):
        if start==0 and t.startswith('{'):
            i=1
            while i<len(t):
                try:
                    key,i=decoder.raw_decode(t,i)
                    if t[i:i+1]!=':': break
                    val,i=decoder.raw_decode(t,i+1)
                    if key==name: return val
                    if t[i:i+1]!=',': break
                    i+=1
                except ValueError:
                    break
        if name in ('path','file_path') and end==arg['source_bytes']:
            # Last scalar value on a typed native file operation. A nested final
            # object would have an additional trailing closing delimiter.
            pat=r'(?<!\\),'+re.escape(json.dumps(name))+r':("(?:(?:\\.)|[^"\\])*")}\Z'
            m=re.search(pat,t)
            if m: return json.loads(m[1])
    return None

def target_path(path,rules):
    if not isinstance(path,str) or not SIMPLE.fullmatch(path): return None
    obj=PurePosixPath(path)
    if '..' in obj.parts or '.'==obj.name or 'gt' in obj.parts or 'memory' in obj.parts: return None
    if str(obj) in rules['files']:
        return str(obj)
    if str(obj.parent) in rules['directories'] and obj.suffix.lower() in rules['family_extensions']:
        return str(obj)
    return None

def outputs(events):
    files,dirs,extensions=set(),set(),set()
    for e in events:
        if e['role']!='user': continue
        for t in fragments(e['text']):
            dirs.update(KNOWN_OUTPUT_DIRECTORY.findall(t))
            for match in re.finditer(r'(?:^|[\s`(])(/(?:tmp_workspace|workspace)/(?:results|outputs?)/(?:[\w@.+-]+/)*[\w@.+-]+\.[A-Za-z0-9]{1,8})(?=[\s`,;:)\]\.]|$)',t):
                files.add(match[1].rstrip('.'))
            for match in re.finditer(r'(?:save|write|output|generate|produce|create|store|deliver)\b[^\n]{0,100}?(?:\*\.|(?:one|each|individual|per.paper|separate)\s+(?:[^\n.]{0,25}?)\.)(bib|json|csv|ics|md|txt)\b',t,re.I):
                extensions.add('.'+match[1].lower())
            for match in re.finditer(r'(?:save|write|output|generate|produce|create|store|deliver)\b[^\n]{0,75}?\b([\w+-]+\.(?:json|csv|ics|md|txt|bib))\b',t,re.I):
                for d in dirs:
                    files.add(str(PurePosixPath(d)/match[1]))
            # Exact file in an output context outside standard output directory.
            for line in t.splitlines():
                if re.search(r'\b(?:save|write|output|produce|store|generate|export|deliver)\b',line,re.I):
                    for found in POSIX_PATH.finditer(line):
                        p=found[0].rstrip('.')
                        if '/results/' in p or '/output/' in p or '/outputs/' in p:
                            files.add(p)
    return {'files':sorted(files),'directories':sorted(dirs),'family_extensions':sorted(extensions)}

def single_shell(command):
    """Parse data only. Never invoke a shell. Whitelist a single read/validator."""
    if not isinstance(command,str) or '\n' in command or '\r' in command: return None
    try:
        lex=shlex.shlex(command,posix=True,punctuation_chars=True)
        lex.whitespace_split=True
        words=list(lex)
    except ValueError:
        return None
    if not words or any(x in {';','&&','||','|','&','>','>>','<','(',')'} for x in words):return None
    if words[0]=='cat' and len(words)==2:
        return 'read',words[1]
    if words[:3] in (['python','-m','json.tool'], ['python3','-m','json.tool']) and len(words)==4:
        return 'json_validate',words[3]
    if words[:3] in (['jq','-e','.'],['jq','-c','.']) and len(words)==4:
        return 'json_validate',words[3]
    if words[:2]==['xmllint','--noout'] and len(words)==3:
        return 'xml_validate',words[2]
    if len(words)==3 and words[:2] in (['python','-c'],['python3','-c']):
        try: tree=ast.parse(words[2])
        except (ValueError,SyntaxError,RecursionError):return None
        if len(tree.body)!=2:return None
        a,b=tree.body
        if not isinstance(a,ast.Import) or len(a.names)!=1 or a.names[0].name!='json' or a.names[0].asname:return None
        if not isinstance(b,ast.Expr):return None
        v=b.value
        if not (isinstance(v,ast.Call) and isinstance(v.func,ast.Name) and v.func.id=='print' and len(v.args)==1 and not v.keywords):return None
        load=v.args[0]
        if not (isinstance(load,ast.Call) and isinstance(load.func,ast.Attribute) and isinstance(load.func.value,ast.Name) and load.func.value.id=='json' and load.func.attr=='load' and len(load.args)==1 and not load.keywords):return None
        obj=load.args[0]
        if not (isinstance(obj,ast.Call) and isinstance(obj.func,ast.Name) and obj.func.id=='open' and not obj.keywords and len(obj.args)==1 and isinstance(obj.args[0],ast.Constant) and isinstance(obj.args[0].value,str)):return None
        return 'python_json_validate',obj.args[0].value
    return None

def valid_observed_parse(mode,response):
    if response is None or len(response)>120000:return False
    try:
        if mode=='json_validate':
            json.loads(response)
            return True
        if mode=='python_json_validate':
            v=ast.literal_eval(response.strip())
            return isinstance(v,(dict,list,str,int,bool,float)) or v is None
        if mode=='xml_validate':
            return bool(re.fullmatch(r'(?:Process exited with (?:code|status) 0|exit code:? 0)\.?',response.strip(),re.I))
    except (SyntaxError,ValueError,RecursionError):
        return False
    return False

def addr(e):
    return {'pos':e['pos'],'id':e['id']}

def collect(packet):
    events=packet['events']
    rules=outputs(events)
    known={}
    for e in events:
        if e['role']=='assistant':
            for c in e['calls']:
                if c['id']:
                    known.setdefault(c['id'],[]).append((e,c))
    receipts={}
    for e in events:
        if e['role']=='toolResult' and e.get('link'):
            receipts.setdefault(e['link'],[]).append(e)
    pairs=[]
    for k,calls in known.items():
        result=receipts.get(k,[])
        if len(calls)==1 and len(result)==1:
            a,c=calls[0];r=result[0]
            if a['pos']<r['pos'] and c['name']==r['tool']:
                pairs.append((a,c,r))
    pairs.sort(key=lambda x:(x[2]['pos'],x[0]['pos']))
    coverage=set()
    units=[]
    descriptions=[]
    def record(name,p,a,r,ancestry=None):
        obj={'class':name, 'target_sha256':digest(p.encode()), 'call':addr(a), 'receipt':addr(r)}
        if ancestry: obj['prior_write']=ancestry
        units.append(obj)
    def unmatched_activity(lo,hi):
        if any(start<hi and end>lo for start,end in packet.get('omitted_event_ranges',[])):return True
        for e in events:
            if lo<e['pos']<hi and e['role']=='assistant':
                for c in e['calls']:
                    if c['name'] in READ: continue
                    if c['name'] in SHELL and single_shell(field(c['arguments'],'command')): continue
                    return True
        return False
    recent={}
    for a,c,r in pairs:
        name=c['name']; arg=c['arguments']
        code=r.get('is_error')
        status='error' if code is True else 'nonerror' if code is False else 'unknown'
        coverage.add((name,status))
        texts=fragments(r['text'])
        text=whole(r['text'])
        observations=[t.strip() for t in texts if t.strip()]
        mode=None; p=None
        if name in WRITE|READ:
            p=field(arg,'path') or field(arg,'file_path')
            mode='write' if name in WRITE else 'read'
        elif name in SHELL:
            parsed=single_shell(field(arg,'command'))
            if parsed: mode,p=parsed
            elif observations: descriptions.append({'scope':'shell_receipt_without_statically_bound_target','call':addr(a),'receipt':addr(r)})
        if isinstance(p,str) and 'memory' in PurePosixPath(p).parts:
            descriptions.append({'scope':'memory_path_outside_deliverable','call':addr(a),'receipt':addr(r)})
        p=target_path(p,rules)
        if not p:continue
        if mode=='write':
            if status=='nonerror' and text and any(OK_WRITE.match(t) and t[OK_WRITE.match(t).end():].rstrip('.\n ')==p for t in [text.strip()]):
                record('target_write_accepted',p,a,r)
                if len(a['calls'])==1:
                    recent[p]={'call':addr(a),'receipt':addr(r)}
                else:
                    recent.pop(p,None)
            else:
                recent.pop(p,None)
            continue
        if mode=='read':
            if status!='nonerror' or not observations or any(ERROR.search(t[:500]) for t in observations):continue
            if any(re.fullmatch(r'\(?(?:no output|empty|success|ok|exit code:? 0)\)?\.?',t,re.I) for t in observations):continue
            record('target_read_content',p,a,r)
            last=recent.get(p)
            if last and len(a['calls'])==1 and last['receipt']['pos']<a['pos'] and not unmatched_activity(last['receipt']['pos'],a['pos']):
                record('target_write_then_read_content',p,a,r,last)
            continue
        if mode and ('validate' in mode):
            if status=='nonerror' and valid_observed_parse(mode,text):
                record('target_syntax_acceptance',p,a,r)
            elif observations and any(SHELL_NEG.search(t) for t in observations):
                record('target_validator_rejection_or_inaccessible',p,a,r)
    return {'coverage':[list(x) for x in sorted(coverage)],'evidence_units':units,
            'unit_classes':sorted({u['class'] for u in units}),'descriptive_observations':descriptions,
            'objective_output_scope':rules, 'matched_call_receipts':len(pairs)}

def select(slots):
    if set(slots)!=set(SLOTS):raise ValueError('exactly S1 through S4 are required')
    traces={name:collect(slots[name]) for name in SLOTS}
    pool=[]
    for left,right in itertools.combinations(SLOTS,2):
        a,b=traces[left],traces[right]
        x,y=({tuple(z) for z in t['coverage']} for t in [a,b])
        u,v=(set(t['unit_classes']) for t in [a,b])
        pool.append({'pair':[left,right], 'union':[list(z) for z in sorted(x|y)],'difference':len(x^y),
                     'classes':sorted(u|v),'two_sided_distinct_evidence':bool(u-v and v-u)})
    baseline=max(pool,key=lambda z:(len(z['union']),z['difference']))
    eligible=[z for z in pool if z['union']==baseline['union'] and set(z['classes'])>set(baseline['classes'])]
    strict=[z for z in eligible if z['difference']==baseline['difference']]
    def best(options):
        return max(options,key=lambda z:(len(z['classes']),z['two_sided_distinct_evidence'])) if options else baseline
    which=best(strict or eligible)
    return {'traces':traces,'all_pairs':pool,'strong_coverage':baseline['pair'],'strict':best(strict)['pair'],
            'candidate':which['pair'],'selection_tier':'strict' if strict else 'within_same_union' if eligible else 'fallback',
            'added_classes':sorted(set(which['classes'])-set(baseline['classes']))}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--support',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args()
    if args.support.name!='support_mixed.json':raise ValueError('only the common capped Support material is eligible')
    data=args.support.read_bytes(); source=json.loads(data)
    if set(source)!=set(TASKS):raise ValueError('require all four registered development tasks')
    result={task:select(source[task]) for task in TASKS}
    out={'common_capped_support_sha256':digest(data),'selector_sha256':digest(Path(__file__).read_bytes()),
         'protocol_sha256':digest((HERE/'selector_protocol.json').read_bytes()),
         'counts':{'tasks':len(result),'supports':len(result)*4,'pairs':len(result)*6,
                      'strict_changes':sum(z['strong_coverage']!=z['strict'] for z in result.values()),
                      'candidate_changes':sum(z['strong_coverage']!=z['candidate'] for z in result.values())},'tasks':result}
    payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
    if args.output.exists() and args.output.read_text()!=payload:raise ValueError('refusing to replace different analysis')
    args.output.write_text(payload)
    print(json.dumps(out['counts']))
if __name__=='__main__':main()
