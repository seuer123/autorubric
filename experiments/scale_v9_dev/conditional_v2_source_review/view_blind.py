"""Print one blind source packet without opening a crosswalk or scoring record."""
import argparse
import sys
sys.dont_write_bytecode=True
from select_blind import HERE,load,sha
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('id',nargs='?');parser.add_argument('--events',nargs='*')
    parser.add_argument('--policy',action='store_true');parser.add_argument('--full-receipts',action='store_true')
    args=parser.parse_args()
    idx={r['id']:r['sha256'] for r in load(HERE/'blind_manifest.json')['cases']}
    if args.id is None:
        for key in idx:
            s=load(HERE/'blind_inputs'/(key+'.json'));print(key,s['endpoint'],len(s['events']))
        return
    assert args.id in idx
    p=HERE/'blind_inputs'/(args.id+'.json');assert sha(p)==idx[args.id];s=load(p)
    print(s['endpoint'],s['question'])
    if args.policy:
        for x in s['policy']:print(x['id'],x['text'])
    for e in s['events']:
        if args.events and e['id'] not in args.events:continue
        print(e['id'],e['role'],end=' ')
        if e.get('tool'):
            print(e['tool'],end=' ')
            if 'arguments' in e:print(e['arguments']);continue
            result=e.get('result')
            if isinstance(result,dict) and not args.full_receipts:
                summary={k:v for k,v in result.items() if k in ('order_id','reservation_id','user_id','status','cabin','insurance','payment_history','return_payment_method_id','exchange_payment_method_id')}
                print(summary,'fields=',list(result))
            else:print(result)
        else:print(e.get('text',''))
if __name__=='__main__':main()
