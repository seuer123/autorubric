"""Count remaining bounded exact native private values without writing or printing them."""
from collections import Counter
from pathlib import Path
import re
import build as b
p=b.base
def discover(v,key='',out=None):
    if out is None:out=set()
    if isinstance(v,dict):
        for k,x in v.items():
            if key in ('credit_card_list','booking_record','booking_history') and isinstance(x,dict):out.add((key,str(k)))
            discover(x,k,out)
    elif isinstance(v,list):
        for x in v:discover(x,key,out)
    elif b.FIELD.fullmatch(key) and v is not None and v!='':out.add((key,str(v)))
    return out
def strings(x):
    if isinstance(x,dict):
        for k,v in x.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(x,list):
        for v in x:yield from strings(v)
    elif isinstance(x,str):yield x
def main():
    cat=p.unstage(p.STAGE/'catalog.gz');flags=Counter();loc=[]
    for t,card in cat.items():
        pub=p.read(b.HERE/f'tasks/{t}.json')
        for slot in ['S1','S2','S3','Q1']:
            path=b.HERE/(f'query/{t}.json' if slot=='Q1' else f'support/{t}/{slot}.json')
            doc=p.read(path); values=discover(card['fixture'])
            for part in p.unstage(p.STAGE/slot/(t+'.gz'))['log']:
                if isinstance(part,list):
                    for m in part:
                        if m['role']=='state_info':discover(m['content'],out=values)
                elif isinstance(part,dict):
                    for k,step in part.items():
                        if not k.startswith('step_'):continue
                        for m in step:
                            if m['role']=='tool':discover(p.plain(m['content']),out=values)
                            if m['role']!='handler_log':continue
                            for expr in m.get('model_response_decoded',[]):
                                try:_,a=p.parse_call(expr)
                                except (TypeError,ValueError,SyntaxError):continue
                                discover(a,out=values)
            raw='\n'.join(list(strings(pub['user_turns']))+list(strings(pub['initial_config']))+[s for e in doc['events'] for key in ['text','args','result','state'] if key in e for s in strings(e[key])])
            for k,s in values:
                if len(s)<3 or s.lower() in b.AMBIGUOUS|{'none','null','default','standard','test','user','false','true'}:continue
                if s.isdigit() and len(s)<6:continue
                if re.search(r'(?<![A-Za-z0-9])'+re.escape(s)+r'(?![A-Za-z0-9])',raw,re.I):
                    flags[k]+=1;loc.append((t,slot,k))
    assert not flags,('leaked private field',list(flags))
    print('0 remaining protected, distinctive native-field values across 112 task/episode pairs.')
if __name__=='__main__':main()
