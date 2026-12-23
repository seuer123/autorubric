"""Recompute sizes against locked packets without opening generated outputs, predictions or labels."""
from pathlib import Path
from audit import HERE, INTAKE, ROOT, read, digest, objhash, restore, run
from codec import packed, encode, decode, nbytes
import json

def prompt_size(p):
    rest={k:v for k,v in p.items() if k!='instruction'}
    return len((p['instruction']+'\n<protocol_data>\n'+packed(rest)+'\n</protocol_data>').encode())

def edge_test():
    raw=['~0','~@44','~~',[None],[None,None],[-1,{'é':True}],[1,-2],[-1.2],[],{},False,'é\n\"']
    sample={'~':raw,'unit':9,'other':[None,[-1]]}
    rows=[sample,sample,{'other':[None,[-1]],'unit':9,'~':raw}]
    body={'tool':'compare','for':'act','result':{'compared':rows,'note':'~@0'}}
    text=packed(body);view={'id':'current','events':[['u','user','literal'],['act','assistant','{}'],['o','tool',text]]}
    enc=encode(view)
    assert enc['compare_dictionary']['shared'] and packed(view)==packed(decode(enc))
    assert packed(encode(view))==packed(enc)

def verify():
    edge_test()
    result=run();assert result==read(HERE/'results.json')
    index=read(ROOT/'query_index.json');slots=read(ROOT/'score_index.json')
    parent_lock=read(ROOT/'scoring.lock.json')['files']
    def anchored(p):assert parent_lock[str(p.relative_to(ROOT.parents[1]))]==digest(p),p
    for p in [ROOT/'query_index.json',ROOT/'score_index.json']:anchored(p)
    views={}
    for s in slots:
        t=s['task']
        if t not in views:views[t]=restore(read(INTAKE/f'query_projected/{t}.json'),read(INTAKE/f'query_native/{t}.json'))
    base_input=next(iter(sorted((ROOT/'score_inputs').glob('*.json'))));anchored(base_input)
    # Use only fixed shared fields to authenticate ALL eight exact restored views, even when no runnable input file exists.
    base=read(base_input); shared={k:base[k] for k in ('input','instruction')}
    for t,v in views.items():assert objhash({**shared,'queries':[v]})==index[t]['digest'],t
    positions={(x['task'],x['arm']):x for x in result['positions']};direct=0
    for s in slots:
        row=positions[s['task'],s['arm']];f=ROOT/f"score_inputs/{s['score_id']}.json"
        pf=ROOT/f"preflight/score/{s['score_id']}.json";anchored(pf)
        if f.exists():
            anchored(f);packet=read(f)
            assert packet['queries']==[views[s['task']]] and prompt_size(packet)==row['before']
            assert prompt_size({**packet,'queries':[encode(views[s['task']])]})==row['after']
            direct+=1
        else:assert row['before']>row['limit']
    out=HERE/'delivery.lock.json'
    if out.exists():
        for n,h in read(out)['files'].items():assert digest(HERE/n)==h
    return {'roundtrip':len(views),'native_rows':result['rows'],'distinct_rows_within_task':result['task_local_distinct_rows'],'whole_runnable_inputs_before_and_after':direct,'remaining_from_frozen_overlimit_receipt':len(slots)-direct,'fits_before':result['before_fits'],'fits_after':result['after_fits']}
if __name__=='__main__':print(json.dumps(verify(),sort_keys=True))
