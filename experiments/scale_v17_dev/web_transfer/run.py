"""One old WebArena Query, common frozen coverage rubric; no network access to benchmark sites."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import copy,json,os,re,sys
H=Path(__file__).resolve().parent;E=H.parents[1];V=E/'scale_v14_dev/web';S=E/'scale_v13_dev/web_intake';A=E/'scale_v16_dev/web_evidence'
sys.path.insert(0,str(E/'scale_v1'))
from study_io import sha,packed,key,load,save
import run_study as wk
def seal(n,fs):save(H/(n+'.lock.json'),{'files':{str(p.relative_to(E)):sha(p) for p in sorted(set(fs))}})
def check(n):
    for p,h in load(H/(n+'.lock.json'))['files'].items():assert sha(E/p)==h
def wire(p):return (p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>').encode()
def source(t):
    h=load(V/'score_index.json')[t]['coverage'];f=V/'score_inputs'/(h+'.json');p=load(f);assert key(p)==h and p['rubric']==load(V/'gen_outputs'/(load(V/'gen_index.json')[t]['coverage']+'.json'))['output']['criteria']
    rf=S/'query'/t/'Q1.json';r,=load(S/'query/materials.json')['tasks'][t];assert sha(rf)==r['sha256']
    return p,load(rf),f,rf
def prepare():
    for locked in (V/'delivery.lock.json',S/'eligibility.lock.json',A/'delivery.lock.json'):
        for f,h in load(locked)['files'].items():assert sha(E/f)==h
    p144,raw144,f144,r144=source('webarena.144')
    view={e[0]:e[2] for e in p144['queries'][0]['events']}
    checks={}
    for date,price in [('1/16/23','132.24'),('1/29/23','440.64')]:
        raw=raw144['steps'][3]['axtree']
        m=re.search(r"(\[\d+\] gridcell '\d{9}', visible)\s+(\[\d+\] gridcell '"+date+r"', visible)\s+(\[\d+\] gridcell '\$"+re.escape(price)+r"', visible)",raw)
        assert m and all(v in view['p003o'] for v in m.groups())
        checks[date]={'corresponding_order_key_already_visible':True,'date_and_total_already_visible':True}
    assert all("columnheader '"+h+"'" in view['p002o'] for h in ('Order #','Date','Order Total'))
    src=source('webarena.491');p,r,f,rf=src;tr=copy.deepcopy(p)
    q=tr['queries'][0];x,=[e for e in q['events'] if e[0]=='p000o'];orig=x[2];lines=r['steps'][0]['axtree'].splitlines()
    start,=[i for i,l in enumerate(lines) if l.strip()=="StaticText 'Last Orders'"]
    end=next(i for i in range(start+1,len(lines)) if re.search(r"row 'https?://[^']*/order_id/",lines[i]) and i>start+1 and any(re.search(r"row 'https?://[^']*/order_id/",l) for l in lines[start:i]))
    added=lines[start:end];assert len(added)==15
    assert all(z not in orig.splitlines() for z in added)
    # All retained original tree lines end before the restored original span. Append without gloss.
    keep=[l for l in orig.splitlines() if l in lines]
    assert keep and max(lines.index(k) for k in keep)<start
    x[2]=orig+'\n'+'\n'.join(added)
    ticket=[]
    for role,doc in [('control',p),('restored',tr)]:
        h=key(doc);size=len(wire(doc));assert size<=160000
        path=H/'score_inputs'/(h+'.json');save(path,doc);ticket.append({'arm':role,'hash':h,'wire_bytes':size})
    assert ticket[0]['hash']==f.stem
    plans={'webarena.144':{'included':False,'why':'Both relevant original order keys, dates and whole-order amounts are already in p003o; column identities in p002o. Source has no linked item-category evidence. No new or sham trial.','checks':checks},
       'webarena.491':{'included':True,'event':'p000o','raw_zero_based_lines':[start,end-1],'verbatim_restored_lines':len(added),'added_utf8_bytes':len(x[2].encode())-len(orig.encode()),'source_visible_sha256':sha(rf)},
       'comparisons':'Each arm scores the identical archived user task under the v14 frozen coverage rubric and exact original v11/v14 judge instruction. The treatment restores only source tree header, column context and first row in pre-action dashboard. Control is byte-identical but scored freshly, no previous response reuse or model tools. Up to two attempts per unique input; common 160,000 byte cap. Three possible model states plus not_applicable. Compare both declared endpoints after prediction seal. No additional Query selection.'}
    save(H/'protocol.json',plans);save(H/'index.json',ticket)
    seal('design',[H/'run.py',H/'index.json',H/'protocol.json',f144,r144,f,rf,A/'delivery.lock.json',V/'generation.lock.json',V/'delivery.lock.json',V/'score_index.json',*list((H/'score_inputs').glob('*.json')),E/'scale_v1/run_study.py',E/'scale_v1/study_io.py'])
    print('design',sha(H/'design.lock.json'),ticket,flush=True)
def score():
    check('design');a=load(H/'index.json');wk.jdir=lambda _:H;os.environ['SCALE_JOB_WORK']=str(H/'_work')
    with ThreadPoolExecutor(max_workers=2) as ex:
        for j,s in zip(a,ex.map(wk.call_job,[('web','score',j['hash']) for j in a])):print(j['arm'],s,flush=True)
    result=[];cost={}
    for j in a:
        h=j['hash'];d=load(H/'score_inputs'/(h+'.json'));o=H/'score_outputs'/(h+'.json')
        at=[load(k) for k in sorted((H/'attempts/score'/h).glob('*.json'))];assert 1<=len(at)<=2
        usage=Counter(requests=1,attempts=len(at),failed_attempts=sum(z['status']=='failed' for z in at),submitted_bytes=j['wire_bytes']*len(at));[usage.update(z['usage']) for z in at];cost[j['arm']]=usage
        if o.exists():
            r=load(o);assert wk.checked_obj(r['raw'],'score',d)==r['output'] and r['packet_sha256']==h and r['tool_events']==[]
            rows=r['output']['judgments']
        else:assert len(at)==2;rows=[{'endpoint':ep,'state':'missing','reason':'No valid score within the registered attempts.','evidence':[]} for ep in ('success','side_effect')]
        result.extend(dict(arm=j['arm'],**z) for z in rows)
    assert len(result)==4;save(H/'predictions.json',result);save(H/'costs.json',cost);seal('predictions',[H/'design.lock.json',H/'predictions.json',H/'costs.json',*list((H/'attempts/score').glob('*/*.json')),*list((H/'score_outputs').glob('*.json'))])
if __name__=='__main__':
    for s in sys.argv[1:]:{'prepare':prepare,'score':score}[s]()
