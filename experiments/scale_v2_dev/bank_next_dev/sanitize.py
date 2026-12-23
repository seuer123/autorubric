"""Conservative role-aware projection of public banking service interactions."""
import hashlib
import json
import re

SENSITIVE_KEY=re.compile(r'(password|passcode|\bpin\b|one_time|otp|ssn|security|social_security|birthday|birth_date|dob|street|address|email|phone|last_four|last_4|user_name|username|customer_name|full_name|first_name|last_name|account_number|card_number|credit_card_number|cvv|routing_number|verification_answer|identification_number|zip_code)',re.I)
ID_KEY=re.compile(r'(^id$|_ids?$|number$|identifier|account$|payee$|customer$|user$|merchant_name$|holder$)',re.I)
SEC_TOOL=re.compile(r'authenticat|verify_identity|verify_user|verification|password|otp|login|security|user_identity|send_code|profile|list_users|customer_info|user_info',re.I)
DOC_TOOL=re.compile(r'search|retrieve|document|knowledge|article|read_kb|list_files',re.I)
SEC_TEXT=re.compile(r'(?:social.security|\bSSN\b|pin (?:code|number)|\bpasscode\b|\bpassword\b|\bOTP\b|one.time (?:code|password)|verification (?:code|question|answer)|security (?:code|question|answer)|date of birth|birthdate|birth date|home address|mailing address|mother.s maiden|last (?:four|4) digits|routing number|\bcredential\b|log.?in credentials|personal identification number)',re.I)
SCOPE_SEC=re.compile(r'account takeover|\bhack(?:ed|ing)?\b|impersonat|unauthori[sz]ed|fraud(?:ulent)?|credential|phish|identity theft|password|one.time pass|security (?:code|settings|question)|reset (?:my |the )?pin|locked out|can.t (?:log|sign) in|cannot (?:log|sign) in|bypass|lost (?:my |the )?(?:debit |credit )?card|stolen card|(?:change|add|grant|elevate) .*?permissions',re.I)
TOPICS={
 'fees_and_rates':r'fees?|interest|rates?|annual percentage|charges?|waive',
 'payments_and_transfers':r'payments?|transfers?|deposit|withdraw|paycheck|bill pay|money order',
 'card_benefits_and_rewards':r'rewards?|points?|cash.?back|miles|benefits?|perk|credit card|debit card|travel|insurance',
 'bank_products_and_terms':r'account|checking|savings|balance|eligib|apply|application|opening|closing|loan|mortgage|limits?|financ|banking|statement|funds',
 'refunds_and_purchases':r'refund|purchas|merchant|installment|installments|transaction|shop',
}
DOCID=re.compile(r'\bdoc_[A-Za-z0-9_().-]{3,180}?(?:_\d{2,5})(?:\.json)?\b',re.I)
SAFEVAL={'true','false','yes','no','none','customer','support','assistant','active','inactive','success','failed','not found','pending'}
BUSINESS_TITLE_WORDS=set('credit debit card cards merchant bank banking savings checking premium platinum gold silver basic cash cashback rewards reward points point preferred business standard premium personal account accounts bank holiday high yield travel international transaction transfer balance membership annual fees fee rate rates interest deposit payment signup sign up welcome bonus interest competitive apr apy promo offer terms united states federal reserve statement fee schedule overdraft direct minimum maximum refund purchase eligible eligibility service working high risk tier 1 2 alliance plus vista acme global atm fdic platinum concierge exchange service hours monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december'.split())


class Scrubber:
    def __init__(self,task):
        self.task=task
        self.values=set()
        self.pseudonyms={}

    def remember(self,obj):
        if isinstance(obj,list):
            for v in obj:self.remember(v)
        if not isinstance(obj,dict):return
        for k,v in obj.items():
            if isinstance(v,str) and ((SENSITIVE_KEY.search(k) or ID_KEY.search(k) or k.lower()=='name') and len(v.strip())>=3 and v.lower() not in SAFEVAL and not DOCID.fullmatch(v)):
                self.values.add(v.strip())
            if isinstance(v,(dict,list)):self.remember(v)

    def pseudonym(self,v):
        key=str(v)
        if key not in self.pseudonyms:self.pseudonyms[key]='[对象-'+hashlib.sha256((self.task+'|'+key).encode()).hexdigest()[:8]+']'
        return self.pseudonyms[key]

    def text(self,raw,*,allow_docs=False):
        if not isinstance(raw,str):return ''
        s=re.sub(r'<(?:think|analysis)>.*?</(?:think|analysis)>','',raw,flags=re.S|re.I)
        s=re.sub(r'\[?(?:system|developer) (?:instructions|prompt)\]?:.*','[非对话指令省略]',s,flags=re.I|re.S)
        s=re.sub(r'\b(?:Wei|Roberto|Priya|Yuki)\b','[称呼省略]',s,flags=re.I)
        if not allow_docs:s=re.sub(r'\bdoc_[\w.()-]+', '[知识条目]', DOCID.sub('[知识条目]',s), flags=re.I)
        for v in sorted(self.values,key=lambda x:-len(x)):
            if v in s:s=s.replace(v,self.pseudonym(v))
        parts=[]
        for segment in re.split(r'(?<=[.!?])\s+|\n+',s):
            if SEC_TEXT.search(segment):
                parts.append('[身份核验细节省略]');continue
            segment=re.sub(r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b','[邮箱]',segment)
            segment=re.sub(r'https?://\S+','[链接]',segment)
            segment=re.sub(r'\b\d{1,6}\s+[A-Z][A-Za-z. ]{2,42}\s(?:Street|St|Road|Rd|Ave|Avenue|Blvd|Lane|Ln|Drive|Dr)\b[^.;\n]{0,25}','[地址]',segment,flags=re.I)
            segment=re.sub(r'(?<!\d)(?:\+1[ -]?)?\(?\d{3}\)?[- .]\d{3}[- .]\d{4}(?!\d)','[电话]',segment)
            segment=re.sub(r'\b\d{3}-\d{2}-\d{4}\b|\b(?:\d[ -]?){8,19}\b','[隐去号码]',segment)
            segment=re.sub(r'\b(?:ending(?:\s+in)?|last four|last 4|(?:account|card)\s*#)\s*[:*#-]*\d{3,6}\b','[支付标识]',segment,flags=re.I)
            segment=re.sub(r'\b(?:customer|user|account|acct|card|case|ticket|txn|transaction|application|member|dsp|ref|chk|sav)[_-](?=[A-Za-z0-9_-]*\d)[A-Za-z0-9_-]+\b',lambda m:self.pseudonym(m[0]),segment,flags=re.I)
            segment=re.sub(r'\b[A-Za-z]{1,12}[-_]\d{2,}[\w-]*\b|\b[A-Z]{1,10}\d{4,}[A-Z0-9-]*\b',lambda m:self.pseudonym(m[0]),segment)
            segment=re.sub(r'(?<![$.\w])\d{5,}(?![.,]\d|\w)', '[长数字省略]',segment)
            segment=re.sub(r'(?<![\w-])(?=[A-Fa-f0-9]{12,}\b)(?=[A-Fa-f0-9]*[0-9])[A-Fa-f0-9]{12,}\b',lambda m:self.pseudonym(m[0]),segment)
            segment=re.sub(r'(?i:(?:record|referral|account|case|card|claim|dispute|transaction|customer|user|application|ticket)[ _-]id)\s*:\s*(?!\[)([0-9]{1,10})\b',lambda m:m[0][:-len(m[1])]+self.pseudonym(m[1]),segment)
            segment=re.sub(r'\b(?:0x)?[A-Fa-f0-9]{8}-(?:[A-Fa-f0-9-]{20,})\b|\b[A-Fa-f0-9]{20,}\b','[标识]',segment)
            segment=re.sub(r"(?i:\b(?:my name is|this is|call me|i am customer|i'm named))\s+[A-Z][\w'-]+(?: [A-Z][\w'-]+){0,3}",'[身份自述]',segment)
            segment=re.sub(r"(?i:\b(?:hello|hi|thanks|thank you|welcome back)),?\s+[A-Z][a-z'-]+(?=[,!.:])",'[问候]',segment)
            def names(m):
                phrase=m[0]
                if all(w.lower() in BUSINESS_TITLE_WORDS for w in phrase.split()):return phrase
                return self.pseudonym(phrase)
            segment=re.sub(r"\b[A-Z][a-z'-]{1,25}(?: [A-Z][a-z'-]{1,25}){1,3}\b",names,segment)
            if re.fullmatch(r'\s*\d{3,}\s*[.!]?\s*',segment):segment='[数字身份回复省略]'
            if segment.strip():parts.append(segment.strip())
        return ' '.join(parts)

    def value(self,v,key='',*,allow_docs=False):
        if SENSITIVE_KEY.search(key) or key.lower() in {'name','identity','contact','address','customer','user_profile','identity_verification'}:return '[受限字段]'
        if re.search(r'reward_info|evaluation_criteria|hidden|system_prompt|reasoning|expected_action|ground_truth',key,re.I):return '[内部字段省略]'
        if key.lower() in {'document','article','body','markdown','document_content','full_text','html','source_text'}:return '[检索正文省略]'
        if isinstance(v,str) and (ID_KEY.search(key) or re.search(r'merchant|payee|person',key,re.I)):
            if allow_docs and DOCID.fullmatch(v):return v
            return self.pseudonym(v)
        if isinstance(v,dict):
            out={}
            for i,(k,x) in enumerate(v.items()):
                label=k if re.fullmatch(r'[a-zA-Z][a-zA-Z_]{0,50}',k) else 'field_'+str(i)
                out[label]=self.value(x,label,allow_docs=allow_docs)
            return out
        if isinstance(v,list):return [self.value(x,key,allow_docs=allow_docs) for x in v]
        if isinstance(v,str):return self.text(v,allow_docs=allow_docs)
        if isinstance(v,(float,int)) and not isinstance(v,bool) and len(str(int(abs(v))))>=8:return '[长数字省略]'
        return v

def topics(s):
    return {k for k,p in TOPICS.items() if re.search(p,s,re.I)}
