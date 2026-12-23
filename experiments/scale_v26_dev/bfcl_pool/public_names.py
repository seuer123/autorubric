"""Mask a publicly self-named actor only when the given token also occurs in a declared full name."""
import hashlib
import json
import re

SELF_REFERENCE = re.compile(r'\bFinally,\s+([A-Z][a-zA-Z-]{2,})\s+seeks\b')
NAME_FIELDS = {'card_holder_name', 'cardholder_name', 'passenger_name'}

def name_tokens(value, key=''):
    if isinstance(value, dict):
        for field, child in value.items():
            yield from name_tokens(child, field)
    elif isinstance(value, list):
        for child in value:
            yield from name_tokens(child, key)
    elif isinstance(value, str) and key in NAME_FIELDS:
        words=re.findall(r"[A-Za-z][A-Za-z'-]+",value)
        if len(words)>1:
            yield from words

def existing_alias(task,token):
    wire=json.dumps([task,token],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    return '[private-'+hashlib.sha256(wire).hexdigest()[:12]+']'

def context(task,card):
    """card is the public native fixture/users object. No episode arguments or labels."""
    full_parts=set(name_tokens(card['fixture']))
    named={match.group(1) for s in card['users'] for match in SELF_REFERENCE.finditer(s)}
    return {part:existing_alias(task,part) for part in sorted(full_parts & named)}

def apply_mask(value, public_context, *, edits=None, path=()):
    """Apply after redaction. Report zero-based character spans in each pre-mask string."""
    if not public_context:return value
    if isinstance(value,dict):
        return {k:apply_mask(v,public_context,edits=edits,path=path+(k,)) for k,v in value.items()}
    if isinstance(value,list):
        return [apply_mask(v,public_context,edits=edits,path=path+(i,)) for i,v in enumerate(value)]
    if not isinstance(value,str):return value
    pat=re.compile(r'(?<![\w-])(?:'+'|'.join(re.escape(x) for x in sorted(public_context,key=lambda s:(-len(s),s)))+r')(?![\w-])')
    def change(m):
        masked=public_context[m.group()]
        if edits is not None:
            edits.append(dict(path=list(path),start=m.start(),end=m.end(),replacement=masked,form='self_reference_name_component'))
        return masked
    return pat.sub(change,value)
