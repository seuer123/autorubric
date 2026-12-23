"""Pseudonym linkage restricted to a verified account's public customer identity and vocatives."""
from collections import defaultdict
import re

PERSON=re.compile(r'\[person-[0-9a-f]{8}\]')
SALUTE=re.compile(r'^(?:(?:thanks|thank you|hello|hi)\s*[,! ]\s*)?\[person-[0-9a-f]{8}\][.!]?$',re.I)
# Recognizable address forms only. An explicit holder/payee or other object remains literal.
VOCATIVE=re.compile(r"(?:\b(?:thanks|thank you|hello|hi|hey|good news|great news)(?:\s+for\s+[\w '’\-]{1,75})?|\bI found (?:your account|the issue)|\b(?:your|this) (?:service back|MMS issue|mobile data issues|frustration)|\b(?:get MMS working again|taking so long))\s*[,!]\s*$",re.I)
SELF=re.compile(r"(?:\b(?:my name is|I am|I'm|I’m|this is)\s*[:=]?\s*(?:\*\*)?)$",re.I)
def direct_address(text,begin,end):
    before=text[:begin];after=text[end:]
    return bool(VOCATIVE.search(before) and re.match(r'(?:\*\*)?\s*(?:[,.!—?:-]|$)',after))
def self_intro(text,begin,end):
    return bool(SELF.search(text[:begin])and re.match(r'(?:\*\*)?(?:\s|[,.!—:;(]|$)',text[end:]))
def only_vocative_fragment(text,fragment):
    if not SALUTE.fullmatch(fragment.strip()):return False
    a=PERSON.search(fragment)[0]
    instances=list(re.finditer(re.escape(a),text))
    return bool(instances) and all(direct_address(text,m.start(),m.end()) for m in instances)
def map_unique(entries):
    idx=defaultdict(set)
    for key,aliases in entries.items():
        for val in aliases:idx[val].add(key)
    return {a:next(iter(ids)) for a,ids in idx.items()if len(ids)==1}
def repair_text(text,role,registry):
    by_alias=map_unique(registry)
    def one(match):
        a=match[0]
        if a not in by_alias:return a
        anchor=(direct_address(text,*match.span()) if role=='assistant' else self_intro(text,*match.span())if role=='user' else False)
        return by_alias[a] if anchor else a
    return PERSON.sub(one,text)
