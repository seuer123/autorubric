import sys
sys.dont_write_bytecode=True
from io_scope import *
from review import run
from checks import replay
if __name__=='__main__':
    for lock in ['delivery.lock.json','source.lock.json']:
        for n,d in load(D/lock)['files'].items():assert sha(D/n)==d,n
    data,states=run()
    assert load(D/'query_conditions.json')['rows']==data and load(D/'endpoint_states.json')['rows']==states
    assert load(D/'independent_checks.json')==replay()
    print('PASS: 9 roster tasks, 18 Q, 6 primary Q, 12 blinded primary endpoint judgments, selected Support witnesses and 4 counterfactuals.')
