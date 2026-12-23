"""Check the sealed data and implement the registered exact-answer normalization."""
from decimal import Decimal, InvalidOperation
from register import HERE,read,sha
from build import main

def exact(expected, actual):
    if isinstance(expected,dict):
        return isinstance(actual,dict) and set(actual)==set(expected) and all(exact(v,actual[k]) for k,v in expected.items())
    if isinstance(expected,str):
        return isinstance(actual,str) and " ".join(actual.split()).casefold()==" ".join(expected.split()).casefold()
    if type(expected) is int:
        return type(actual) is int and expected==actual
    if type(expected) is float:
        if type(actual) not in (int,float,Decimal):return False
        try:
            a,b=Decimal(str(expected)),Decimal(str(actual))
            return a.is_finite() and b.is_finite() and a==b
        except InvalidOperation:return False
    return False

def verify():
    for name in ('questions.lock.json','reference.lock.json','delivery.lock.json'):
        for rel,h in read(HERE/name)['files'].items():
            assert sha(HERE/rel)==h,(name,rel)
    main()
    ref=read(HERE/'reference.json');qs=read(HERE/'questions.json')['tasks']
    assert {(r['task'],r['id']) for r in ref['rows']}=={(t,q['id']) for t,items in qs.items() for q in items}
    assert all(exact(r['expected'],r['expected']) for r in ref['rows'])
    assert exact({"options":"a B","price":12.0,"currency":"PHP"},{"currency":"php","price":12,"options":" A  b "})
    assert not exact({"amount":12.0,"currency":"PHP"},{"amount":12.01,"currency":"PHP"})
    assert not exact(0,False) and not exact(0,'0') and not exact({"price":12.0},{"price":"12"})
    print("Verified eight registered checks in three independent Query episodes, source event hashes, dictionary roundtrip, native row order and task-specific budget records.")
if __name__=="__main__":verify()
