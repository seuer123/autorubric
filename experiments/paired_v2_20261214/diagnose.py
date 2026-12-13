"""Exploratory family-held-out thresholding. Do not use as the zero-shot endpoint."""
from analyze import *
from math import inf

def family_index():
    ref=OLD.parent/'reference_contrast_20261214'
    families={r['task_id']:r['domain']+'/'+r['tool_sequence'].split('|')[-1]
              for r in table(ref/'tau/tasks.csv')}
    families.update({r['task_id']:'template/'+r['template'] for r in table(ref/'web/index.csv')})
    for r in map(json.loads,(ref/'private/coding/official_reference.jsonl').open()):
        paths=re.findall(r'^diff --git a/tests/([^/]+)/',r['test_patch'],re.M)
        families[r['instance_id']]='test/'+(paths[0] if paths else 'other')
    return families


def threshold(data):
    scores=sorted(set(x for x,y in data))
    choices=[scores[0]-1,scores[-1]+1]+[(x+y)/2 for x,y in zip(scores,scores[1:])]
    p=sum(y for x,y in data);n=len(data)-p
    assert p>0 and n>0
    def key(k):
        benefit=sum((x>k)==bool(y) and (n if y else p) or 0 for x,y in data)
        return -benefit,abs(k),k
    return min(choices,key=key)


def diagnose(rows):
    fam=family_index()
    fitted=[];audit=[]
    for domain in ('tau','web','coding'):
        group=[r for r in rows if r['split']==domain]
        for f in sorted({fam[r['task']] for r in group}):
            train=[r for r in group if fam[r['task']]!=f]
            test=[r for r in group if fam[r['task']]==f]
            assert not ({r['task'] for r in train}&{r['task'] for r in test})
            cut={a:threshold([(r[a+'_margin'],r['target']) for r in train]) for a in ARMS}
            audit.append(dict(split=domain,family=f,train=len(train),heldout=len(test),**cut))
            for r in test:
                case=dict(r,family=f)
                for a in ARMS:case[a]=int(r[a+'_margin']>cut[a])
                fitted.append(case)
    return fitted,audit


def main():
    rows,stats,errs=inputs()
    assert stats==N
    fitted,audit=diagnose(rows)
    write(ROOT/'thresholds.csv',audit)
    write(ROOT/'calibrated_cases.csv',fitted)
    score,changes=summarize(fitted)
    write(ROOT/'calibrated_scores.csv',score)
    print('Exploratory',[(r['split'],r['arm'],r['n'],r['correct']) for r in score if r['subset']=='all'])
    second=supplementary(rows)
    assert len(second)==len(rows)
    order=[]
    for k in N:
        g=[r for r in second if r['split']==k]
        for a in ARMS:
            order.append(dict(split=k,arm=a,n=len(g),
                   order_disagreements=sum(r[a+'_forward']!=r[a+'_reverse'] for r in g),
                   correct_forward=sum(r[a+'_forward']==r['target'] for r in g),
                   correct_reverse=sum(r[a+'_reverse']==r['target'] for r in g)))
    write(ROOT/'order.csv',order)
    samples=[r for r in rows if r['split']=='coding']
    print('nonempty accuracy',sum(int(r['reference']!='no_change')==r['target'] for r in samples),len(samples))

if __name__=='__main__':main()
