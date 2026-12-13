"""Repair doubly-qualified unittest selectors with Python 3.11. Keep initial labels."""
import json
from collections import Counter
import django_eval as dj
import retry_tests as retry
from prepare import ROOT, P, read, write, save, table


def duplicated_selector(ref):
    for key in ref['FAIL_TO_PASS']:
        m = dj.RX.fullmatch(key)
        if m and m[2].endswith('.' + m[1]):
            return True
    return False


def main():
    dj.OUT = P/'resolved'
    dj.setup = retry.setup
    dj.modules = retry.resolve
    refs = {r['instance_id']:r for r in map(json.loads, dj.REF.open())}
    jobs = [j for j in table(ROOT/'plan.csv') if j['domain']=='coding']
    final, second = [], []
    for j in jobs:
        k = j['task']
        row = read(P/'verified'/k/'result.json')
        second.append(row)
        out = dict(row, used_repair=0, repair_reason='')
        if row['status']=='unknown' and not row['masked'] and duplicated_selector(refs[k]):
            attempt = dj.evaluate((j, refs[k]))
            out['repair_reason'] = attempt['reason']
            if attempt['status'] != 'unknown':
                out.update(attempt, used_repair=1)
        save(P/'resolved_final'/k/'result.json', out)
        final.append(out)
    assert len(final) == 84
    write(ROOT/'django_second.csv', second)
    tmp = P/'django_resolved.csv'
    write(tmp, final)
    tmp.replace(ROOT/'django_final.csv')
    print(Counter(r['reason'] for r in final))


if __name__ == '__main__':
    main()
