"""Print only visible evidence, record manual decisions, never load scoring tables."""
import sys,hashlib,json,csv,re
from pathlib import Path
D=Path(__file__).resolve().parent
V=D.parent/'paired_v2_20261214'
def rows(f):
    with f.open() as g:return list(csv.DictReader(g))
def read(f):return json.loads(f.read_text())
def sha(x):return hashlib.sha256(x.encode()).hexdigest()
def key(r):return sha('judge-v3-review-'+r['token'])
def plan():
    data=rows(V/'plan.csv')
    return {s[0]+str(i):r for s in ('tau','web','coding') for i,r in enumerate(sorted((r for r in data if r['split']==s),key=key),1)}
def clip(v,n):
    return v if len(v)<=n else v[:2*n//3]+' ... '+v[-n//3:]
def squash(v):
    v=re.sub(r'\[MASK_(\w+?)_[0-9a-f]+\]',r'~\1',v)
    return ' '.join(v.replace('\\n',' ').split())
def evidence(q):
    goal=squash(q['goal'])
    obs=q['obs']
    if q['domain']=='web':
        act,_,rest=obs.partition('Final page excerpts:')
        page,_,ans=rest.partition('Submitted answer:')
        words=lambda text:set(re.findall(r'[a-z0-9]{3,}',text.lower()))-{'the','with','and','link','that','this','for','are','from','how','what'}
        want=words(ans);ask=words(goal)
        lines=[squash(re.sub(r'\[\d+\]','',l)) for l in page.splitlines() if len(l.strip())>5]
        best=sorted(set(lines),key=lambda l:(-len(want&words(l))*2-len(ask&words(l)),l))
        return goal.removeprefix('Task: ')+' => '+clip(squash(ans),470)+' | '+(' '.join(best[:4]))[:205]
    if q['domain']=='coding':
        diff=obs.split('Final diff:')[-1].strip()
        if diff=='<empty>':return goal[:48]+' | EMPTY'
        changes=[l[0]+l[1:].strip() for l in diff.splitlines() if l and l[0] in '+-' and not l.startswith(('---','+++'))]
        return clip(goal,340)+' | '+clip(' '.join(changes),1050)
    summary=[]
    lines=obs.splitlines()
    users=[i for i,l in enumerate(lines) if re.match(r'^\d+ User ',l)]
    final=max((i for i,l in enumerate(lines) if re.match(r'^\d+ Agent ',l)),default=-1)
    for i,line in enumerate(lines):
        p=line.split(' ',2)
        if len(p)<2 or not p[0].isdigit():continue
        role=p[1];t=squash(p[2]) if len(p)>2 else ''
        if role=='User':
            if i not in (users[0],users[-1]) and re.match(r"^(my (email|name)|it.s |hi,? (my|i.m)|sure,? my )",t,re.I) and len(t)<119:continue
            summary.append('U '+clip(t,212 if i==users[0] else 139))
        elif role=='Agent':
            if i==final:summary.append('A '+clip(t,203))
        elif role=='Tool':
            if any(x in t[:45].lower() for x in ('error','cannot','failed','invalid')):summary.append('!'+t[:120])
        elif not role.startswith(('get_','list_','search_','find_','calculate','think')):
            if role=='transfer_to_human_agents':summary.append('HANDOFF')
            else:
                rec=lines[i+1] if i+1<len(lines) else ''
                status=re.search(r'"status":\s*"([^"]+)"',rec)
                summary.append(role+' '+clip(t,230)+' >'+(status[1] if status else squash(rec[6:])[:45]))
    return ' '.join(summary)
def order(r):return 'AB' if sha('mix-'+r['token'])[0]<'8' else 'BA'
def rules(r):
    a=read(V/'private/results'/r['token']/'rules.json')
    return [squash(a[k]['text']) for k in order(r)]
def run():
    data=plan()
    cmd=sys.argv[1]
    s=sys.argv[2]
    if cmd=='policy':
        pol=set()
        for k,r in data.items():
            if k.startswith('t'):pol.add(read(V/'private/inputs'/r['token']/'query.json')['policy'])
        print('\n'.join(sorted(pol)));return
    if cmd=='full':
        for n in sys.argv[3:]:
            r=data[s+n];q=read(V/'private/inputs'/r['token']/'query.json')
            print(n,q['goal'],q['obs'])
        return
    start,end=map(int,sys.argv[3:5])
    keys=[s+str(i) for i in range(start,end+1)]
    stem=s+str(start)+'-'+str(end)
    direct=D/(stem+'.txt')
    review=D/(stem+'.review')
    if cmd=='show':
        for k in keys:
            r=data[k];q=read(V/'private/inputs'/r['token']/'query.json')
            print(k,evidence(q))
    if cmd=='direct':
        notes=sys.stdin.read().strip().splitlines()
        assert len(notes)==len(keys),(len(notes),len(keys))
        with direct.open('x') as f:
            for k,x in zip(keys,notes):
                i,p,n=x.split(' ',2);assert i==k[1:] and p in ['0','1','0?','1?'] and n
                print(k,p,n,file=f)
    if cmd=='rules':
        assert direct.exists()
        for k in keys:
            x,y=rules(data[k]);print(k,x,'/',y)
    if cmd=='review':
        assert direct.exists()
        notes=sys.stdin.read().strip().splitlines()
        d=[l.split()[1][0] for l in direct.read_text().splitlines()]
        pairs=''.join(notes[0].split())
        assert len(pairs)==len(keys) and set(pairs)<=set('=xy!'),(len(pairs),len(keys))
        changes={s+l.split(' ',1)[0]:l.split(' ',1)[1] for l in notes[1:]}
        assert set(changes)=={k for k,x in zip(keys,pairs) if x!='='}
        with review.open('x') as f:
            for k,x,p in zip(keys,pairs,d):
                print(k,*[int(p)^int(x in ('!',a)) for a in ('x','y')],changes.get(k,'-'),file=f)
if __name__=='__main__':run()
