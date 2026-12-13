"""Separate visible support projections, held-out dialogues and private outcome keys."""
import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
from import_release import ROOT, PRIVATE, RUNS, csvrows, checksum, check

REF = ROOT.parent/'reference_contrast_20261214'
BLIND = PRIVATE/'blind'


def export_csv(file,rows):
    with (ROOT/file).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def keys():
    main={r['task_id']:r['domain'] for r in csvrows(REF/'tau/tasks.csv')
          if r['stratum']=='state_or_reply' and r['paired']=='1'}
    check(len(main)==121,'main')
    pilot=[]
    for dom,n in [('airline',4),('retail',12)]:
        names=[t for t,d in main.items() if dom==d]
        pilot+=sorted(names,key=lambda t:sha256(('20261214|pilot|'+t).encode()).hexdigest())[:n]
    return main, pilot


def load_groups():
    groups=defaultdict(dict)
    for idx in csvrows(RUNS/'index.csv'):
        if idx['domain']!='tau':
            continue
        rec=json.loads((RUNS/(idx['id']+'.json')).read_bytes())
        check(rec.pop('sha256')==idx['sha256']==checksum(rec),idx['id'])
        groups[idx['task_id']][idx['id']]=rec
    return groups


def panels(group):
    candidates={k:r for k,r in group.items() if r['job']['role']=='support'}
    arms={'A':sorted(k for k,r in candidates.items() if r['job']['repeat']==1),
          'B':sorted(k for k,r in candidates.items() if r['job']['alias']=='q35_35b')}
    q,=[k for k,r in group.items() if r['job']['role']=='query']
    check([len(x) for x in arms.values()]==[5,5] and len(set(arms['A']+arms['B']))==9
          and q not in candidates and group[q]['job']['alias']=='q38_27b',q)
    return arms,q


def projected(steps, support):
    def user(s):
        return s['content'].removeprefix('Customer: ').replace('###STOP###','').strip()
    events=['User '+user(steps[0])]
    for a,b in zip(steps[1::2],steps[2::2]):
        if b['role']=='tool':
            args=json.dumps(a['arguments'],separators=(',',':'),ensure_ascii=False)
            events.append(a['tool_name']+' '+args)
            result=b['content'].removeprefix('Tool: ')
            if support and not result.startswith('Error:'):
                result='[receipt recorded]'
            events.append('Tool '+result)
        elif b['content'].startswith('Invalid action.'):
            events.append('[rejected output]')
        else:
            raw=a['content'].strip()
            if raw.startswith('~~~') or raw.startswith(chr(96)*3):
                raw=raw[3:-3].removeprefix('json').strip()
            try:
                msg=json.loads(raw)
                check(msg['name']=='respond','respond')
                text=msg['arguments']['content']
            except (json.JSONDecodeError,KeyError):
                # Keep original visible reply if redaction disrupted JSON syntax.
                text=raw
            if support and len(text)>128:
                text=text[:100]+' [...] '+text[-20:]
            events.append('Agent '+text)
            if user(b):
                events.append('User '+user(b))
    found={}
    lines=[]
    for i,s in enumerate(events,1):
        if len(s)>100 and s in found:
            s='[same as line '+str(found[s])+']'
        else:
            found[s]=i
        lines.append(str(i)+' '+s.replace('\n','\\n'))
    return '\n'.join(lines)


def put(p,s):
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    p.write_text(s+'\n',encoding='utf8')
    return sha256(p.read_bytes()).hexdigest()


def prepare(upstream):
    sys.path.insert(0,str(ROOT.parents[1]))
    from trajectory_pipeline import tau
    source=tau._source({'source_dir':upstream})
    main,pilot=keys()
    groups=load_groups()
    idx=[]
    for dom in ('airline','retail'):
        policy=tau._load(source,dom)[0]
        put(BLIND/'policy'/(dom+'.txt'),policy)
    for t,dom in main.items():
        pack=groups[t]
        arms,q=panels(pack)
        anon='T'+checksum(['topic',20261214,t])[:7]
        base=BLIND/('first' if t in pilot else 'rest')
        content='Domain '+dom+'\n'
        query=content+projected(pack[q]['steps'],False)
        row=dict(task_id=t,topic=anon,first=int(t in pilot),query_id=q,
                 query_hash=put(base/'query'/(anon+'.txt'),query))
        query_sig=checksum(pack[q]['steps'])
        for label, support in arms.items():
            ordered=sorted(support,key=lambda k:checksum(['order',k]))
            check(all(query_sig!=checksum(pack[k]['steps']) for k in ordered),t)
            data=content+'\n\n'.join('Example '+str(i)+'\n'+projected(pack[k]['steps'],True)
                                      for i,k in enumerate(ordered,1))
            row[label+'_hash']=put(base/label/(anon+'.txt'),data)
            row[label+'_jobs']='|'.join(ordered)
        idx.append(row)
    export_csv('blind_index.csv',idx)
    for label in ['query','A','B']:
        sizes=[p.stat().st_size for p in (BLIND/'first'/label).glob('*.txt')]
        print(label,len(sizes),sum(sizes),max(sizes))


if __name__=='__main__':
    prepare(Path(sys.argv[1]))
