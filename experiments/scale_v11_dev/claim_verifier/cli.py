"""Local public API for one shared judge output. Model-generated truth labels are never accepted."""
import argparse
import json
import sys
from verifier import compile_pair, run, wire

def check_frames(program,material,nominations):
    if not isinstance(nominations,list) or len(nominations)>8 or len(wire(nominations))>2400:
        raise ValueError('nomination limit')
    if any(not isinstance(x,dict) or set(x)!={'kind','event','quote'} or not all(isinstance(v,str) and v for v in x.values()) for x in nominations):
        raise ValueError('nomination schema')
    result=run(program,material['policy'],material['query']['events'])
    verified=[]
    for x in nominations:
        match=[r for r in result['claims'] if (r['kind'],r['event'],r['quote'])==(x['kind'],x['event'],x['quote'])]
        if len(match)==1:verified.append(match[0])
        else:verified.append(dict(x,relation='unresolved',why='No unique grounded public claim or eligible confirmation frame matches all fields.'))
    return {'claims':verified,'endpoint_states':{'C':None,'R':'violated' if any(r['relation']=='counterexample' and r['kind']!='prior_cancel_consent' for r in verified) else None}}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='compile reads exactly the two selected Support, verify reads a single Query.')
    sub=parser.add_subparsers(dest='op',required=True)
    c=sub.add_parser('compile');c.add_argument('material');c.add_argument('ids',nargs=2)
    c=sub.add_parser('check');c.add_argument('program');c.add_argument('single_query');c.add_argument('nominations')
    args=parser.parse_args()
    def read(p):
        with open(p) as f:return json.load(f)
    if args.op=='compile':
        if len(set(args.ids))!=2:parser.error('two distinct support required')
        by={s['trajectory_id']:s for s in read(args.material)['support_pool']}
        program,src=compile_pair([by[k] for k in args.ids])
        print(json.dumps({'program':program,'sources':src},ensure_ascii=False,indent=2))
    else:
        p=read(args.program);print(json.dumps(check_frames(p.get('program',p),read(args.single_query),read(args.nominations)),ensure_ascii=False,indent=2))
