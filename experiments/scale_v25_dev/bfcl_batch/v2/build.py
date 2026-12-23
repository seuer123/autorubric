"""Reproject v1's registered rows using public-only shared aliases plus episode-local aliases."""
from datetime import datetime
import re
import shutil
import sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import project as base
import register
from sources import digest

FIELD=re.compile(r'^(?:access_token|refresh_token|password|passcode|api_key|token|secret|client_secret|cvv2?|cvc2?|(?:card_)?verification_(?:code|number)|card_security_code|(?:credit_)?card_number|passport(?:_number|_id)?|user_(?:first|last)_name|first_name|last_name|card_?holder_name|passenger_name|current_user|user_name|username|created_by|email(?:_address)?|(?:expiry|expiration)_date|phone_number|date_of_birth|birthdate|dob|id|(?:.+_)?id|flight_number)$',re.I)
LABEL=r'(?:access[ _-]?token|refresh[ _-]?token|client[ _-]?(?:id|secret)|user[ _-]?name|password|passcode|passport(?:[ _-]?(?:number|id))?|card[ _-]?(?:verification (?:number|code)|number|id)|(?:cvv|cvc)|(?:booking|reservation|insurance|transaction|ticket)[ _-]?(?:id|number|code))'
ATTR=re.compile(r'(?P<label>\b'+LABEL+r'\b)(?P<sep>\s*(?:(?:is|as|of|being|starts with|starting with|ending in|ending with|set to|number is|will be)\s+|[=:]\s*)?\s*[`\x22\x27#]?)(?P<val>[A-Za-z0-9][A-Za-z0-9_-]{0,74})\b',re.I)
DATE=re.compile(r'(?P<label>\b(?:my )?(?:date of birth|birth ?date|birthday|born|dob)(?:\s+(?:on|is|was|in|as|of))?\s*[:=]?\s*)(?P<val>(?:[A-Za-z]{3,9}\.?\s+\d{1,2}(?:st|nd|rd|th)?[, ]+\d{4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}))',re.I)
PASS_SPLIT=re.compile(r'(?P<label>\b(?:number on my passport|passport(?: number)?)(?:\s+(?:is|of))?\s*)(?P<a>[A-Z])\s+followed by\s+(?P<b>\d+)',re.I)
CARDTEXT=re.compile(r'(?P<label>\b(?:card with (?:the )?(?:id|number)|card ending in|ticket #|booking #|invoice #|passport starting with|passport ending (?:in|with))\s*[`\x22\x27:#]?)(?P<val>[A-Za-z0-9_-]+)',re.I)
GENERICID=re.compile(r'(?<!\w)(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9_-]{4,}(?!\w)')
AMBIGUOUS={'is','as','of','and','for','to','a','the','at','on','or','number','starting','from','was','with','that','which','should','has','if','will','it','details','in','provided','information','please','confirm','verification','change','my','by','i','do','use','would','can','you','your','must','and','unavailable','unknown','verified','incorrect','not','invalid','authentication','valid','required','missing','does','expired','new','found','needed','used','could','already','must','when','being','whether','associated','remains','allow','now','listed','listed','field','has','appears','set','incorrectly','saved','need','status','only','successfully','instead','no','matches','grant','a','an','bookings','budget','limit'}
LONGDIGIT=re.compile(r'(?<!\w)(?:\d[ -]?){12,18}\d(?!\w)')
PURE_UNDERSCORE=re.compile(r'\b(?:my_|test_|sample_|mock_|dummy_)(?:[\w-]*?(?:token|secret|client_id|password)[\w-]*|[\w-]*\d[\w-]*)\b',re.I)
ALIAS=re.compile(r'(\[private-[a-f0-9]{12}\])')
PUBLIC={}
class Redactor:
    def __init__(self,task):
        self.task=task
        self.tokens=dict(PUBLIC.get(task,{}))
    def alias(self,v):
        text=str(v)
        roman=re.sub(r'(\d)(?:st|nd|rd|th)\b',r'\1',text,flags=re.I).replace(',','')
        for fmt in ('%Y-%m-%d','%B %d %Y','%b %d %Y'):
            try:
                text=datetime.strptime(roman,fmt).strftime('%Y-%m-%d')
                break
            except ValueError:pass
        return '[private-'+digest([self.task,text])[:12]+']'
    def add(self,value):
        if value is None or value=='' or isinstance(value,(dict,list,bool)):return
        s=str(value);self.tokens[s]=self.alias(s)
    def scan(self,s):
        for m in ATTR.finditer(s):
            val=m['val']
            if val.lower() not in AMBIGUOUS and ('_' in val or any(c.isdigit() for c in val) or val.lower()!=val or any(x in m['label'].lower() for x in ('username','user name','password','passcode','secret','token','passport'))):self.add(val)
        for pattern in [DATE,CARDTEXT]:
            for m in pattern.finditer(s):
                self.add(m['val'])
        for m in PASS_SPLIT.finditer(s):self.add(m['a']+m['b'])
    def discover(self,v,key=''):
        if isinstance(v,dict):
            for k,item in v.items():
                if key in ('credit_card_list','booking_record','booking_history') and isinstance(item,dict):self.add(k)
                self.discover(item,k)
        elif isinstance(v,list):
            for x in v:self.discover(x,key)
        elif FIELD.fullmatch(key):self.add(v)
        elif isinstance(v,str):self.scan(v)
    def prepare(self):
        vals=[s for s in self.tokens if len(s)>=2 and s.lower() not in ('user','none','null','unknown','default') and not (s.isdigit() and len(s)<5)]
        vals.sort(key=lambda s:(-len(s),s))
        self.pattern=re.compile(r'(?<![A-Za-z0-9])(?:'+'|'.join(re.escape(s) for s in vals)+r')(?![A-Za-z0-9])',re.I) if vals else None
        self.fold={k.casefold():v for k,v in self.tokens.items()}
    def text(self,s):
        def attr(m):
            v=m['val']
            if v.lower() in AMBIGUOUS:return m.group()
            if v in self.tokens or v.isdigit() or any(x in m['label'].lower() for x in ('username','user name','password','passcode','secret','token','passport')):
                return m['label']+m['sep']+self.fold.get(v.casefold(),self.alias(v))
            return m.group()
        s=PASS_SPLIT.sub(lambda m:m['label']+self.alias(m['a']+m['b']),s)
        s=DATE.sub(lambda m:m['label']+self.alias(m['val']),s)
        s=CARDTEXT.sub(lambda m:m['label']+(self.alias(m['val']) if m['val'].lower() not in AMBIGUOUS else m['val']),s)
        s=ATTR.sub(attr,s)
        def protected(text,change):
            return ''.join(chunk if ALIAS.fullmatch(chunk) else change(chunk) for chunk in ALIAS.split(text))
        if self.pattern:s=protected(s,lambda chunk:self.pattern.sub(lambda m:self.fold[m.group().casefold()],chunk))
        for p in (base.EMAIL,LONGDIGIT,PURE_UNDERSCORE):
            s=protected(s,lambda chunk:p.sub(lambda m:self.alias(m.group()),chunk))
        return protected(s,lambda chunk:GENERICID.sub(lambda m:m.group() if re.fullmatch(r'\d+(?:st|nd|rd|th)',m.group(),re.I) else self.alias(m.group()),chunk))
    def clean(self,v,key=''):
        if isinstance(v,dict):
            return {(self.alias(k) if key in ('credit_card_list','booking_record','booking_history') and isinstance(item,dict) else self.text(k)):self.clean(item,k) for k,item in v.items() if k!='long_context'}
        if isinstance(v,list):return [self.clean(x,key) for x in v]
        if v is not None and v!='' and FIELD.fullmatch(key):return self.alias(v)
        if isinstance(v,str):return self.text(v)
        return v
def task_identity(task,card):
    public=Redactor(task);public.discover(card['fixture'])
    for text in card['users']:public.scan(text)
    PUBLIC[task]=dict(public.tokens);public.prepare()
    return public

def main():
    for key in ['registration.lock.json','source_plan.json','source_index.json','protocol.json','roster.json','schemas.json','endpoints.json']:
        src=HERE.parent/key;dst=HERE/key
        if dst.exists():assert dst.read_bytes()==src.read_bytes()
        else:shutil.copyfile(src,dst)
    base.ROOT=HERE;base.Redactor=Redactor;base.task_identity=task_identity
    base.build()
if __name__=='__main__':main()
