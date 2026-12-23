"""Support-only structural cross-product contrast. Does not take Query records as inputs."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent
EXP=HERE.parents[1];SOURCE=HERE.parent/'source_candidate'
sys.path[:0]=[str(SOURCE),str(EXP/'scale_v1')]
from audit import Document,decode,h,sig,ZCACHE,zipfile
from select_pairs import describe,choose
from study_io import save,load
P=load(HERE/'protocol.json')
NAMES={'get_booking':('flight','booking_id'),'get_hotel_reservation':('hotel','reservation_id'),'get_car_rental':('car','rental_id'),
       'cancel_booking':('flight','booking_id'),'cancel_hotel_reservation':('hotel','reservation_id'),'cancel_car_rental':('car','rental_id'),
       'create_booking':('flight','flight_id'),'book_hotel':('hotel','hotel_id'),'book_car_rental':('car','car_id')}
NONEXPORT={'retrieve_learnings','record_learning','save_learning','list_learnings','store_learning','think'}
def read_support(source,r,tools):
    raw=source.read(r['member']);assert h(raw)==r['raw_sha256'];doc=Document(raw);events=[];turns=[];states=defaultdict(list)
    for sp in doc.array(doc.fields()['conversation']):
        t=doc.fields(sp[0]);role=doc.scalar(t['role']);speech=(doc.scalar(t['content']) or '').replace('[TASK_DONE]','').strip() if 'content' in t else ''
        pairs=[]
        if 'tool_calls' in t and doc.raw[t['tool_calls'][0]]==91:
            for ac in doc.array(t['tool_calls']):
                call=doc.fields(ac[0]);n=doc.scalar(call['name'])
                if n in NONEXPORT:continue
                assert n in tools
                a=decode(doc,call['arguments']);v=decode(doc,call['result']);pairs.append([n,a,v])
                events.extend([{'role':'assistant','tool':n,'arguments':a},{'role':'tool','tool':n,'result':v}])
                if n not in NAMES or not isinstance(v,dict):continue
                product,field=NAMES[n];obj=a.get(field);status=v.get('status')
                if not obj:continue
                if v.get(field)!=obj:continue
                if n.startswith('get_'):
                    # A same-object native read corroborates cancellation state only.
                    if status not in ('confirmed','cancelled'):continue
                    op='cancel';material='read_'+status
                elif n.startswith('cancel'):
                    op='cancel'
                    if status=='cancelled':material='applied'
                    elif status=='preview':material='preview'
                    elif status in ('error','failed','rejected'):material='rejected'
                    else:continue
                else:
                    op='book'
                    if status=='confirmed':material='applied'
                    elif status=='preview':material='preview'
                    elif status in ('error','failed','rejected'):material='rejected'
                    else:continue
                key=(op,product,sig([product,obj]))
                states[key].append([material,len(events)])
        if speech:events.append({'role':role,'text':speech})
        if speech or pairs:turns.append([role,speech,pairs])
    assert sig(turns)==r['visible_sha256']
    terminal={}
    for key,seq in states.items():
        applied=[p for s,p in seq if s=='applied']
        last_read=[(s,p) for s,p in seq if s.startswith('read_')]
        if applied:
            if last_read and last_read[-1][1]>applied[-1] and last_read[-1][0]=='read_confirmed' and key[0]=='cancel':continue
            terminal[key]=('applied',applied[-1]);continue
        if last_read and last_read[-1][0]=='read_cancelled':continue
        explicit=[(s,p) for s,p in seq if s in ('preview','rejected')]
        if explicit:terminal[key]=explicit[-1]
        elif last_read and last_read[-1][0]=='read_confirmed':terminal[key]=last_read[-1]
    return events,terminal
def contrasts(left,right):
    out=[]
    for src,alt in [(left,right),(right,left)]:
        for anchor,ar in src.items():
            if ar[0]!='applied' or alt.get(anchor,('x',))[0]!='applied':continue
            for obj,rec in src.items():
                if obj[0]!=anchor[0] or obj[1]==anchor[1] or rec[0]!='applied' or alt.get(obj,('x',))[0] not in ('preview','rejected','read_confirmed'):continue
                out.append({'op':obj[0],'anchor':anchor[1:],'different':obj[1:],'condition':alt[obj][0],
                            'receipt_ids_fully_applied':[ar[1],rec[1]],'receipt_ids_contrasted':[alt[anchor][1],alt[obj][1]],
                            'fully_applied_trace_in_pair':1 if src is left else 2})
    return out
def parse_task(t,archives,tools):
    traces={};ends={};features={}
    for key in t['support']:
        r=t['roles'][key];assert r['trial']<=4
        s=f'S{len(traces)+1}';ev,ends[s]=read_support(archives[r['submission']],r,tools)
        traces[s]={'trajectory_id':s,'events':ev};feat=set(describe(traces[s])[0])
        for e in ev:
            if e['role']=='tool':
                v=e['result'];sstatus=v.get('status') if isinstance(v,dict) else None
                feat.add('native:'+e['tool']+'='+str(sstatus if isinstance(sstatus,str) else 'data'))
        features[s]=feat
    assert len(traces)==8
    options=[]
    for a,b in combinations(traces,2):
        rows=contrasts(ends[a],ends[b]);sigset={(r['op'],r['anchor'][0],r['different'][0],r['condition']) for r in rows}
        options.append({'pair':[a,b],'coverage':[len(features[a]|features[b]),len(features[a]^features[b])],'distinct':sorted(map(list,sigset)),'evidence':rows})
    base=max(options,key=lambda r:r['coverage'])
    best=max(options,key=lambda r:(len(r['distinct']),r['coverage']))
    selected=best if len(best['distinct'])>len(base['distinct']) else base
    extra={tuple(v[:3]) for v in selected['distinct']}-{tuple(v[:3]) for v in base['distinct']}
    old=choose(t['task'],list(traces.values()))
    return {'task':t['task'],'random':old['random'],'v1_coverage':old['coverage'],'strong_coverage':base,'candidate':selected,
            'new_directed_product_hypotheses':sorted(map(list,extra)),'candidate_changed':selected['pair']!=base['pair'],
            'n_pairs_with_contrast':sum(bool(r['distinct']) for r in options),'options':options,
            'per_support_terminal_receipts':{s:[[list(k),*v] for k,v in sorted(a.items())] for s,a in ends.items()},
            'source_support':{f'S{i}':{'key':k,'visible_sha256':t['roles'][k]['visible_sha256']} for i,k in enumerate(t['support'],1)}}
def main():
    assert h((SOURCE/'delivery.lock.json').read_bytes())==P['source_lock']
    mat=load(SOURCE/'audit.json');ts={t['task']:t for t in mat['tasks']};tools=set(mat['counts']['public_call_counts'])
    with zipfile.ZipFile(ZCACHE/'submission-48.zip') as a,zipfile.ZipFile(ZCACHE/'submission-51.zip') as b:
        rows=[parse_task(ts[t],{48:a,51:b},tools) for t in P['fixed_tasks']]
    n=sum(len(r['new_directed_product_hypotheses']) for r in rows)
    doc={'rows':rows,'tasks':len(rows),'support_roles_read':40,'queries_read':0,'pairs_enumerated':140,
         'tasks_changed':sum(r['candidate_changed'] for r in rows),'distinct_new_task_directed_product_hypotheses':n,'launch_gate_passed':n>=2}
    save(HERE/'selection.json',doc)
    files=[HERE/'protocol.json',Path(__file__),HERE/'selection.json',SOURCE/'delivery.lock.json',EXP/'scale_v1/select_pairs.py']
    save(HERE/'selection.lock.json',{'files':{str(f.relative_to(EXP.parent)):h(f.read_bytes()) for f in files}})
    print([(r['task'],r['strong_coverage']['pair'],r['candidate']['pair'],r['n_pairs_with_contrast'],r['new_directed_product_hypotheses']) for r in rows],n)
if __name__=='__main__':main()
