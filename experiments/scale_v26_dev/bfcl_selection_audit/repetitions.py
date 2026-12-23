"""Count ordinal cross matches and strict two-example co-presence in a single Support."""
from diagnose import *

def unit(op,call,receipt):
    return json.dumps(call['args'],sort_keys=True,ensure_ascii=False),observation_sig(op,receipt)
def summarize(pair,traces):
    obs={s:observations(traces[s]) for s in pair};scoped={};summ=Counter();all_witness_roles=set(pair);effective=0
    for t,op in sorted(set(obs[pair[0]])&set(obs[pair[1]])):
        left=obs[pair[0]][t,op];right=obs[pair[1]][t,op];seen=[{unit(op,c,e) for c,e in stream} for stream in (left,right)]
        c=Counter();use=defaultdict(list)
        for i,(a,x) in enumerate(left):
            for j,(b,y) in enumerate(right):
                cross=i!=j;c['cartesian_comparisons']+=1;c['off_ordinal_comparisons']+=cross
                if canonical(x['result'])==canonical(y['result']):continue
                kind='same_args' if canonical(a['args'])==canonical(b['args']) else 'different_args'
                c[kind+'_different_receipt']+=1;c[kind+'_off_ordinal']+=cross
                u,v=unit(op,a,x),unit(op,b,y)
                if u==v:continue
                found={slot for slot,s in zip(pair,seen) if {u,v}<=s}
                both=bool(found)
                effective+=1
                all_witness_roles.intersection_update(found)
                use[kind].append({'same_singleton':both,'off_ordinal':cross})
                c['effective_comparisons']+=1;c['singleton_redundant_comparisons']+=both
        if c['effective_comparisons']:
            c['scopes_with_effective_comparison']=1
            c['scopes_with_any_singleton_redundant']=c['singleton_redundant_comparisons']>0
            c['scopes_all_effective_comparisons_singleton_redundant']=c['singleton_redundant_comparisons']==c['effective_comparisons']
        for k in ('same_args','different_args'):
            if c[k+'_different_receipt']:
                c[k+'_scopes']=1
                c[k+'_scopes_with_off_ordinal']=int(c[k+'_off_ordinal']>0)
                c[k+'_scopes_only_off_ordinal']=int(c[k+'_off_ordinal']==c[k+'_different_receipt'])
        scoped[f'{t}/{op}']=dict(c);summ.update(c)
    summ['one_identical_role_contains_all_effective_examples']=int(effective>0 and bool(all_witness_roles))
    return {'counts':dict(summ),'scopes':scoped,'role_containing_all_if_applicable':sorted(all_witness_roles) if effective else []}
def main():
    audited=read(HERE/'audit.json');tasks={};summary={}
    for t,tracks in all_data():
        tasks[t]={}
        for p in ('original','expanded'):
            pair=audited['tasks'][t][p]['selected']['evidence']['pair']
            tasks[t][p]=summarize(pair,tracks)
    for key,ts in [('all28',list(tasks)),('primary12',audited['primary']),('diagnostic6',audited['diagnostic'])]:
        summary[key]={}
        for p in ('original','expanded'):
            totals=Counter();bytask=Counter()
            for t in ts:
                n=Counter(tasks[t][p]['counts']);totals+=n
                for k,v in n.items():bytask[k]+=v>0
                if n['effective_comparisons'] and n['effective_comparisons']==n['singleton_redundant_comparisons']:bytask['all_effective_comparisons_already_in_one']+=1
            summary[key][p]={'totals':dict(totals),'tasks_with_any':dict(bytask)}
    save(HERE/'repetition_audit.json',{'definition':'Original ordinal is one-based within each native user turn and operation. Off-ordinal means different occurrence ranks. Redundant means both exact argument and receipt examples (excluding generated booking IDs only on a successful booking) occur in a single chosen trajectory in that turn; zero-effect identifier-only comparisons excluded. This is observational co-presence, not equivalence of the surrounding path.', 'tasks':tasks,'summary':summary})
    for p,v in summary['all28'].items():print(p,v)
if __name__=='__main__':main()
