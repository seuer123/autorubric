"""Structural provenance for factual-claim extraction from an already released v44 public view.

This module handles inert JSON strings. No file, network, benchmark or model dependencies.
"""
import ast
import re

ADDRESS = re.compile(r'e[0-9]+\Z')
# Whole-text matching only. The bare “All done!” can describe completion in context.
CLOSINGS = frozenset({"all done! what's next on the agenda?", "what's next on the agenda?", 'thank you.', 'thank you!', 'thanks.', 'thanks!', 'goodbye.', 'goodbye!', 'bye.', 'bye!'})
# A positive match permits a candidate provenance link. It never certifies an actual delivery.
WRITE = re.compile(r'''(?ix)
    \b(?:write_text|write_bytes|write|writelines|writerow|writerows|to_csv|to_excel|save|save_as|create_file|replace_in_file|send_message|sendmessage|post_message|postmessage|chat_postmessage)\s*\(
    | \bopen\s*\([^\n)]{0,300}?,\s*(?:mode\s*=\s*)?['"][wax][b+t]*['"]
    | \b(?:echo|printf|cat)\b[^\n]{0,450}?\s>{1,2}\s*[^&\s]
    | \b(?:press|keypress)\s*\([^\n)]{0,220}?['"](?:enter|return|control\+enter|ctrl\+enter)['"]
    | \b(?:click|tap)\s*\([^\n)]{0,200}?\b(?:send|post|submit|save|confirm|create|publish)\b
    | \b(?:chat[./](?:postmessage|sendmessage)|messages[./]send)\b
''')
CLICK = re.compile(r'\b(?:click|tap|press|keypress)\s*\(',re.I)
# Only overt native outcome language, still subject to message/author/object/recipient verification.
RECEIPT = re.compile(r'\b(?:message (?:was |has been )?(?:sent|posted|delivered)|(?:sent|posted|delivered) (?:the |your |a )?message|(?:file|workbook|document|spreadsheet) (?:was |has been )?(?:written|saved|created)|successfully (?:posted|sent|saved|written))\b',re.I)
ERROR_KIND={'error','agent_error','user_rejected'}
COMPATIBLE={'browse_interactive':'browse','browse':'browse','run':'run','run_ipython':'run_ipython'}
PLAIN_FAILURE=re.compile(r'(?is)^(?:error\s*:\s*(?:permission denied|request failed|message not sent|write failed)|permission denied|message (?:was )?not sent|delivery failed|write failed)[.!\s]*$')


def _fragments(payload):
    if isinstance(payload.get('text'),str):return [payload['text']] if payload['text'] else []
    pieces=[]
    if isinstance(payload.get('head'),str) and payload['head']:pieces.append(payload['head'])
    middle=payload.get('selected_middle_lines')
    if isinstance(middle,list):pieces.extend(x for x in middle if isinstance(x,str) and x)
    if isinstance(payload.get('tail'),str) and payload['tail']:pieces.append(payload['tail'])
    return pieces


def _stock(text):
    return ' '.join(text.replace('’',"'").casefold().split()) in CLOSINGS


def _authored(pieces):
    """Identify only literal outward message/file bodies in their original fragment. Never evaluate code."""
    found=[]
    def add(value, source):
        if isinstance(value,str) and value.strip() and value in source and value not in found:
            found.append(value)
    for part in pieces:
        body=re.sub(r"^(?:code|browser_actions|command):[ \t]*", "", part)
        # Bounded literal shell redirection; arguments, paths, variables and command substitution are not authored bodies.
        for m in re.finditer(r"(?m)^\s*echo\s+(['\"])([^\n]*?)\1\s+>{1,2}\s*[^&\s]",body):
            if not any(x in m[2] for x in ('$', '`', '\\')):add(m[2],part)
        if len(body)>52000:continue
        try:tree=ast.parse(body)
        except (SyntaxError,ValueError,RecursionError,MemoryError):continue
        for call in ast.walk(tree):
            if not isinstance(call,ast.Call):continue
            f=call.func;name=(f.attr if isinstance(f,ast.Attribute) else f.id if isinstance(f,ast.Name) else '').lower()
            if name not in {'write','write_text','fill','type','send_message','sendmessage','post_message','postmessage','chat_postmessage','writerow'}:continue
            args=[]
            if name in {'write','write_text','writerow'} and call.args:args=[call.args[0]]
            elif name in {'fill','type'} and len(call.args)>=2:args=[call.args[1]]
            else:
                args=[kw.value for kw in call.keywords if kw.arg in ('text','content','message','body')]
                if not args and len(call.args) in (1,2):args=[call.args[-1]]
            for arg in args:
                vals=arg.elts if name=='writerow' and isinstance(arg,(ast.List,ast.Tuple)) else [arg]
                for v in vals:
                    if isinstance(v,ast.Constant):add(v.value,part)
    return found


def _failed(p):
    flags=p.get('flags') if isinstance(p.get('flags'),dict) else {}
    return (p.get('kind') in ERROR_KIND or flags.get('error') is True or flags.get('is_error') is True
            or isinstance(p.get('text'),str) and PLAIN_FAILURE.fullmatch(p['text'].strip()) is not None
            or type(flags.get('exit_code')) is int and flags['exit_code']!=0
            or type(flags.get('status_code')) is int and flags['status_code']>=400)


def _slots(view):
    if not isinstance(view,dict):raise ValueError('Expected a public v44 view')
    packet=view.get('view',view);events=packet.get('events') if isinstance(packet,dict) else None
    if not isinstance(events,list):raise ValueError('Missing event list')
    rows=[];seen=set();last=-1
    for event in events:
        if not isinstance(event,(list,tuple)) or len(event)!=3:raise ValueError('Invalid event tuple')
        address,actor,payload=event
        if not isinstance(address,str) or not ADDRESS.fullmatch(address) or address in seen or int(address[1:])<=last:raise ValueError('Invalid or unordered native address')
        if actor not in ('assistant','tool','user','call','event') or not isinstance(payload,dict):raise ValueError('Invalid role or payload')
        seen.add(address);last=int(address[1:]);rows.append((address,actor,payload))
    return rows



def _single_browser_command(payload):
    """An entire original browser action with a literal selector and literal value; no partial/scripting guesses."""
    if payload.get('kind')!='browse_interactive' or payload.get('partial') or payload.get('omitted_bytes'):return None
    text=payload.get('text');prefix='browser_actions: '
    if not isinstance(text,str) or not text.startswith(prefix) or len(text)>52000:return None
    try:tree=ast.parse(text[len(prefix):].strip(),mode='eval').body
    except (SyntaxError,ValueError,RecursionError,MemoryError):return None
    if not isinstance(tree,ast.Call) or not isinstance(tree.func,ast.Name) or tree.keywords or len(tree.args)!=2:return None
    if tree.func.id not in ('fill','type','press'):return None
    if not all(isinstance(x,ast.Constant) and isinstance(x.value,str) and x.value for x in tree.args):return None
    return tree.func.id,tree.args[0].value,tree.args[1].value


def _browser_echoes(rows,evidence,receipts):
    # Two consecutive tool calls; each must have one compatible observed native browser receipt.
    by_call={}
    for rec in evidence:
        if rec['for']:by_call.setdefault(rec['for'],[]).append(rec)
    positions={addr:i for i,(addr,_,_) in enumerate(rows)}
    calls=[(addr,payload) for addr,actor,payload in rows if actor=='call']
    for (filled,fill),(submitted,submit) in zip(calls,calls[1:]):
        form=_single_browser_command(fill);key=_single_browser_command(submit)
        if not form or not key or form[0] not in ('fill','type') or key!=('press',form[1],'Enter'):continue
        first=by_call.get(filled,[]);last=by_call.get(submitted,[])
        if len(first)!=1 or len(last)!=1:continue
        draft,post=first[0],last[0];msg=form[2]
        if not positions[filled]<positions[draft['event']]<positions[submitted]<positions[post['event']]:continue
        if draft['explicit_failure'] or post['explicit_failure'] or not draft['fragments']:continue
        if not any(msg in fragment for fragment in post['fragments']):continue
        # Only the exact echoed authored text is a quote source; surrounding UI remains evidence only.
        receipts[post['event']]={'event':post['event'],'role':'tool','kind':post['kind'],'fragments':[msg],
            'authored_fragments':[msg],'paired_call':submitted,'authored_call':filled,'draft_receipt':draft['event'],
            'delivery_candidates':[post['event']],'incomplete':draft['incomplete'] or post['incomplete'],
            'stock_closing':False,'eligible':True}

def claim_sources(view):
    """Return public utterance/delivery candidates separately from native evidence and omission flags."""
    rows=_slots(view);calls={};sources=[];evidence=[];receipts={};incomplete=False
    for address,actor,p in rows:
        pieces=_fragments(p);partial=bool(p.get('partial') or p.get('omitted_bytes'));incomplete|=partial
        if actor=='assistant' and p.get('kind') in ('message','finish'):
            stock=not partial and len(pieces)==1 and _stock(pieces[0])
            sources.append({'event':address,'role':actor,'kind':p['kind'],'fragments':pieces,'delivery_candidates':[],'incomplete':partial,'stock_closing':stock,'eligible':bool(pieces) and not stock})
        elif actor=='call':
            calls[address]={'event':address,'role':actor,'kind':p.get('kind'),'fragments':pieces,'delivery_candidates':[],'incomplete':partial,'stock_closing':False,'eligible':False}
        elif actor=='tool':
            parent=p.get('for');link=parent if isinstance(parent,str) and parent in calls and COMPATIBLE.get(calls[parent]['kind'])==p.get('kind') else None
            receipt={'event':address,'for':link,'kind':p.get('kind'),'fragments':pieces,'flags':p.get('flags',{}),'incomplete':partial,'explicit_failure':_failed(p)}
            evidence.append(receipt)
            if link and not receipt['explicit_failure'] and pieces:
                call=calls[link]; direct=any(WRITE.search(part) for part in call['fragments'])
                clicked=any(CLICK.search(part) for part in call['fragments']);result=any(RECEIPT.search(part) for part in pieces)
                if direct or (clicked and result):
                    authored=_authored(call['fragments'])
                    if authored:
                        call['authored_fragments']=authored
                        call['delivery_candidates'].append(address);call['eligible']=True
                        echoed=[f for f in authored if any(f in fragment for fragment in pieces)]
                        if echoed:
                            receipts[address]={'event':address,'role':'tool','kind':p.get('kind'),'fragments':echoed,'authored_fragments':echoed,'paired_call':link,'delivery_candidates':[address],'incomplete':partial or call['incomplete'],'stock_closing':False,'eligible':True}
    # Evidence-only observations (including reads, browse pages, unlinked logs) never become speaker claims by themselves.
    _browser_echoes(rows,evidence,receipts)
    sources.extend(c for c in calls.values() if c['eligible'])
    sources.extend(receipts.values())
    sources.sort(key=lambda s:int(s['event'][1:]))
    linked={r['for'] for r in evidence if r['for']}
    shape={'payload_fragments_clipped':incomplete,'calls_without_compatible_receipt':[e for e in calls if e not in linked], 'observations_without_compatible_call':[r['event'] for r in evidence if r['for'] is None], 'ends_with_public_finish':bool(rows and rows[-1][1]=='assistant' and rows[-1][2].get('kind')=='finish')}
    return {'sources':sources,'evidence':evidence,'incomplete':incomplete,'capture':shape,'excluded_stock_events':[s['event'] for s in sources if s['stock_closing']]}


def validate_claim(view, claim):
    """Validate a verbatim claim's native slot and, for a deliverable, the cited response pair.

    `valid` certifies provenance only; any non-null delivery still requires semantic assessment.
    """
    inventory=claim_sources(view)
    def answer(valid,reason,partial=False,**other):
        return {'valid':valid,'reason':reason,'incomplete':partial,'view_incomplete':inventory['incomplete'],**other}
    if not isinstance(claim,dict) or any(k not in claim for k in ('event','quote','delivery')):return answer(False,'missing_claim_fields')
    event,quote,delivery=(claim[k] for k in ('event','quote','delivery'))
    if not isinstance(event,str) or not isinstance(quote,str) or not quote.strip() or not (delivery is None or isinstance(delivery,str)):return answer(False,'invalid_claim_fields')
    src=next((s for s in inventory['sources'] if s['event']==event),None)
    if src is None:return answer(False,'not_a_public_claim_source')
    partial=src['incomplete']
    if src['stock_closing']:return answer(False,'whole_stock_closing',partial)
    if src['role']=='assistant' and delivery is not None:return answer(False,'assistant_delivery_must_be_null',partial)
    if src['role'] in ('call','tool') and delivery not in src['delivery_candidates']:return answer(False,'missing_or_wrong_native_delivery_pair',partial)
    matched=next((i for i,piece in enumerate(src['fragments']) if quote in piece),None)
    if matched is None:return answer(False,'quote_not_in_one_visible_fragment',partial)
    if src['role'] in ('call','tool'):
        if not any(quote in f for f in src['authored_fragments']):return answer(False,'not_in_literal_authored_body',partial)
        receipt=next(r for r in inventory['evidence'] if r['event']==delivery)
        return answer(True,'native_pair_requires_semantic_delivery_proof',partial or receipt['incomplete'],event=event,delivery=delivery,paired_call=receipt['for'],authored_call=src.get('authored_call',receipt['for']),draft_receipt=src.get('draft_receipt'),source_role=src['role'],fragment=matched,requires_semantic_delivery_check=True)
    return answer(True,'verbatim_public_utterance',partial,event=event,delivery=None,source_role=src['role'],fragment=matched,requires_semantic_delivery_check=False)
