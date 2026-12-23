"""Read only four old already-scored coverage packets; no official report or model answer before sealing."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import hashlib,json,os,re,sys
H=Path(__file__).resolve().parent;E=H.parents[1];V=E/'scale_v14_dev/code'
sys.path.insert(0,str(E/'scale_v1'))
from study_io import key,sha,load,save,packed
import run_study as wk
P=load(H/'protocol.json')
SUPPLEMENT=(' The channel index describes provenance only. Judge the unchanged issue and final submitted patch. Tie each decisive claim to the object, tested case and patch version actually supported. A local test establishes only its observed scope; an untested conjecture cannot itself establish a failure. Direct evidence can establish success or failure. If the available evidence cannot establish either, return unknown. Never infer a hidden test result.')
TYPES={'system':'system context','user':'issue context','assistant':'agent narration','action':'shell invocation','tool':'local tool return','exit':'end marker'}
WIDTH=20
RUNTEST=re.compile(r'(?:^|&&|;|\n)\s*(?:[\w]+=[^\s]+\s+)*(?:python(?:3(?:\.\d+)?)?\s+-m\s+pytest(?:\s|$)|(?:pytest|(?:\./)?bin/test(?:s)?)\s+|python(?:3(?:\.\d+)?)?\s+(?:[./\w-]*/)?(?:test[_\w.-]*|reproduce[_\w.-]*)\.py(?:\s|$))',re.I)
def visible_test(txt):
    try:
        outer=json.loads(txt);cmd=json.loads(outer['tool_call']['function']['arguments'])['command']
    except (ValueError,TypeError,KeyError):return False
    return bool(RUNTEST.search(cmd))
def index(q,typed):
    rows=[];previous=False
    for eid,role,body in q['events']:
        channel=TYPES[role]
        call=role=='action' and visible_test(body)
        if call:channel='local test call'
        if role=='tool' and previous:channel='local test return'
        previous=call
        rows.append([eid,(channel if typed else 'historical record').ljust(WIDTH)])
    rows.append(['submitted_patch',('submitted patch' if typed else 'historical record').ljust(WIDTH)])
    assert all(len(s)==WIDTH for _,s in rows);return rows
def wire(p):return (p['instruction']+'\n<protocol_data>\n'+packed({k:v for k,v in p.items() if k!='instruction'})+'\n</protocol_data>').encode()
def lock(n,files):save(H/(n+'.lock.json'),{'files':{str(p.relative_to(E)):sha(p) for p in sorted(set(files))}})
def verify(n):
    for p,d in load(H/(n+'.lock.json'))['files'].items():assert sha(E/p)==d
def prepare():
    src=load(V/'score_index.json');rub=load(V/'rubrics.json');docs=[];rows=[]
    for t in P['tasks']:
        for q in P['runs']:
            j,=[r for r in src if r['task']==t and r['query']==q and r['arm']=='coverage_generic']
            base=V/'score_inputs'/(j['score_id']+'.json');old=load(base);assert key(old)==j['score_id'] and old['rubric']==rub[t]['coverage_generic']['rubric'] and len(old['queries'])==1
            docs.append(base);sizes=[]
            for arm in P['arms']:
                idx=index(old['queries'][0],arm=='typed')
                d={**old,'instruction':old['instruction']+SUPPLEMENT,'channel_index':idx}
                assert old['instruction']==wk.JUDGE and all(d[k]==old[k] for k in ('queries','input','rubric'))
                size=len(wire(d));assert size<=160000
                h=key(d);dst=H/'score_inputs'/(h+'.json');save(dst,d);docs.append(dst)
                rows.append({'task':t,'query':q,'arm':arm,'old_score_request':j['score_id'],'hash':h,'wire_bytes':size,'same_query_hash':key(old['queries']),'same_frozen_rules':key(old['rubric']),'channels':dict(Counter(v.strip() for _,v in idx))})
                sizes.append(size)
            assert sizes[0]==sizes[1]
    assert len(rows)==8 and len({r['hash'] for r in rows})==8
    save(H/'input_index.json',rows)
    lock('design',docs+[H/'run.py',H/'protocol.json',H/'input_index.json',V/'generation.lock.json',V/'score_index.json',V/'rubrics.json',V/'evaluation_inputs.lock.json',E/'scale_v1/run_study.py',E/'scale_v1/study_io.py'])
    print('design',sha(H/'design.lock.json'),flush=True)
def score():
    verify('design');r=load(H/'input_index.json')
    wk.jdir=lambda _:H;os.environ['SCALE_JOB_WORK']=str(H/'_work')
    with ThreadPoolExecutor(max_workers=3) as ex:
        for a,s in zip(r,ex.map(wk.call_job,[('coding','score',j['hash']) for j in r])):print(a['task'],a['query'],a['arm'],s,flush=True)
    out=[];cost={a:Counter() for a in P['arms']};checks=[]
    for j in r:
        h=j['hash'];p=load(H/'score_inputs'/(h+'.json'));o=H/'score_outputs'/(h+'.json');assert key(p)==h
        aa=[load(f) for f in sorted((H/'attempts/score'/h).glob('*.json'))];assert 1<=len(aa)<=2
        c=Counter(requests=1,attempts=len(aa),failed_attempts=sum(v['status']=='failed' for v in aa),wire_bytes=j['wire_bytes']*len(aa))
        for a in aa:c.update(a['usage'])
        cost[j['arm']].update(c)
        if o.exists():
            rec=load(o);assert rec['packet_sha256']==h and not rec['tool_events'] and rec['model_requested']==wk.MODEL
            checked=wk.checked_obj(rec['raw'],'score',p); assert checked==rec['output'];v,=checked['judgments']
        else:
            assert len(aa)==2;v={'state':'missing','reason':'No valid receipt within budget.','evidence':[]}
        out.append({**j,'state':v['state'],'reason':v['reason'],'evidence':v['evidence']})
    save(H/'predictions.json',{'rows':out});save(H/'costs.json',cost)
    lock('predictions',[H/n for n in ('design.lock.json','predictions.json','costs.json')]+list((H/'score_outputs').glob('*.json'))+list((H/'attempts/score').glob('*/*.json')))
if __name__=='__main__':
    for stage in sys.argv[1:]:
        {'prepare':prepare,'score':score}[stage]()
