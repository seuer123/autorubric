"""Independent byte budgets, selection-order guards and receipt observability checks."""
from run import ARMS,HERE,TASKS,change,load,nbytes,need,old,score_input,verify
from collections import Counter

def check():
    verify('design.lock.json')
    idx=load(HERE/'score_index.json')
    counts=Counter()
    for t in TASKS:
        refs={}
        for arm in ARMS:
            a=load(score_input(arm,t));b=load(HERE/'score_inputs'/(idx[t][arm]+'.json'))
            need({k:v for k,v in a.items() if k!='queries'}=={k:v for k,v in b.items() if k!='queries'},'only Query may change')
            aa=a['queries'][0];bb=b['queries'][0];need(aa['id']==bb['id'] and [(x[0],x[1]) for x in aa['events']]==[(x[0],x[1]) for x in bb['events']],'preserve identity, order and role')
            need(nbytes(bb)<=nbytes(aa),'query byte budget')
            for oe,ne in zip(aa['events'],bb['events']):
                need(nbytes(ne[2])<=nbytes(oe[2]),'event budget')
                if oe[1]!='tool' or '[VISIBLE EXCERPT: middle omitted]' not in oe[2]:need(oe==ne,'non-target event changed')
            refs[arm]=(aa,bb)
        need(refs[ARMS[0]]==refs[ARMS[1]],'arms share exact Q bytes')
        aa,bb=refs[ARMS[0]]
        counts['tasks']+=1;counts['events']+=len(aa['events']);counts['changed_observations']+=sum(x!=y for x,y in zip(aa['events'],bb['events']))
        counts['original_query_bytes']+=nbytes(aa);counts['state_changes_query_bytes']+=nbytes(bb)
        if t=='webarena.586':
            text_new=next(z for eid,_,z in bb['events'] if eid=='p013o');text_old=next(z for eid,_,z in aa['events'] if eid=='p013o')
            need('submitted your review for moderation' in text_new and 'submitted your review for moderation' not in text_old and 'TimeoutError' in text_new and 'TimeoutError' in text_old,'receipt plus competing transport signal')
    print(dict(counts))
if __name__=='__main__':check()
