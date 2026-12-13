"""Supplementary order check. Keep original calls and share only the identical query prefix."""
import time
import infer as base
from infer import ROOT,P,table,read,save,sha,clean,common,enc,branch,forward,make_prompt_cache,rubric,GOALS,END,JUDGE,mx,mlx_lm
from pathlib import Path

def secondary(c,core,d,generated):
    out={}
    for a in ('direct','A','B'):
        suffix=('Use this task checklist:\n'+clean(generated[a]['text'])+'\n') if a!='direct' else ''
        common_tail=suffix+GOALS[d['domain']]+'\nAudit the final outcome against the request. Unsupported claims alone do not establish success. Select one label only.\n'
        choices=['A. Success\nB. Failure','A. Failure\nB. Success']
        margins=[]
        for options in choices:
            branch(c,len(core))
            tail=enc(common_tail+options+'\nAnswer with A or B.'+END)
            logits=forward(c,tail)
            x,y=logits[mx.array([enc('A')[0],enc('B')[0]])].tolist()
            margins.append(x-y)
        net=(margins[0]-margins[1])/2
        out[a]=dict(first=margins[0],second=-margins[1],margin=net,decision=int(net>0))
    return out

def run(t):
    sources=P/'inputs'/t
    outputs=P/'results'/t
    if (outputs/'counter.json').exists():return
    start=time.monotonic()
    saved=(outputs/'judgments.json').exists()
    if not saved:
        c=make_prompt_cache(base.model)
        context=None
        generated={}
        for a in ['A','B']:
            d=read(sources/(a+'.json'))
            if context is None:
                context=common(d);mx.eval(forward(c,context))
            assert common(d)==context
            ids=base.prompt(d)
            text,n=rubric(c,ids)
            generated[a]=dict(text=text,n=n,prompt_tokens=len(ids)+len(context),digest=sha(str(context+ids)))
            branch(c,len(context))
        save(outputs/'rules.json',generated)
        del c
    else:generated=read(outputs/'rules.json')
    elapsed=time.monotonic()-start
    d=read(sources/'query.json')
    c=make_prompt_cache(base.model)
    core=common(d)+enc(JUDGE+'\nExecution:\n'+clean(d['obs'])+'\n')
    mx.eval(forward(c,core))
    scores={}
    for a in ['direct','A','B']:
        suffix=('Use this task checklist:\n'+clean(generated[a]['text'])+'\n') if a!='direct' else ''
        tail=enc(suffix+GOALS[d['domain']]+' Answer Yes or No only.'+END)
        scores_vec=forward(c,tail)
        yes,no=scores_vec[mx.array([9454,2753])].tolist()
        scores[a]=dict(decision=int(yes>no),yes_minus_no=yes-no,tokens=len(core)+len(tail),digest=sha(str(core+tail)))
        branch(c,len(core))
    if not saved:
        save(outputs/'judgments.json',dict(scores=scores,rule_seconds=elapsed,total_seconds=time.monotonic()-start,
                                          version=sha(Path(base.__file__).read_text()),runner=sha(Path(__file__).read_text())))
    original=read(outputs/'judgments.json')['scores']
    assert all(scores[a]['digest']==original[a]['digest'] for a in scores)
    extra=secondary(c,core,d,generated)
    save(outputs/'counter.json',dict(scores=extra,seconds=time.monotonic()-start,
         repeat_equal=(scores==original),prior=saved,version=sha(Path(__file__).read_text())))
    print(t,round(time.monotonic()-start,2),len(core),'verify' if saved else 'new',flush=True)
    mx.clear_cache()

if __name__=='__main__':
    base.model,base.tok=mlx_lm.load(str(P/'model'))
    assert all(len(enc(k))==1 for k in ['A','B']) and enc('Yes')==[9454] and enc('No')==[2753]
    for row in table(ROOT/'plan.csv'):run(row['token'])
