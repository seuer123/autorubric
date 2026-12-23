"""Bind the harmless public shopping-catalog sort goal and the domain's generic validation contract."""
from urllib.request import urlopen, Request
import re,json
from register import HERE,REV,D,write


def main():
    doc='https://raw.githubusercontent.com/ServiceNow/WorkArena/e885130962f61fb64ac305497996a46cfc7d18f0/src/browsergym/workarena/tasks/list.py'
    with urlopen(Request(doc,headers={'User-Agent':'static-source-metadata'}),timeout=22) as stream:b=stream.read(200000)
    assert D(b)=='f321e9a0ea0f6481b909c04d2c40148040264c9f7593590d4f7a945dcf7d3d3d'
    lines=b.decode().splitlines()
    assert 'getOrderBy()' in lines[503] and 'ORDERBY' in lines[529]
    head=json.loads((HERE/'headers.json').read_bytes())['S1']
    with urlopen(Request(head['url'],headers={'Range':'bytes=0-8191','User-Agent':'registered-bounded-field-audit'}),timeout=20) as stream:raw=stream.read(8193)
    assert D(raw)==head['first_8192_sha256']
    goal=json.loads(re.search(rb'"goal"\s*:\s*("(?:[^"\\]|\\.)*")',raw)[1])
    assert D(goal.strip().encode())==head['header_identity_hashes']['goal']
    known=set('sort the service catalog item items list by following fields in this order from to then and ascending descending alphabetically a z please cost category price name title active availability description type date created updated start end order unit can be ordered recurring frequency delivery time model manufacturer class model quantity list is using of on column true false fulfillment automation level'.split())
    assert set(re.findall(r'[A-Za-z]+',goal.lower()))<=known and not re.search(r'@|https?:|\d{5,}',goal)
    write('public_task.json',{'goal':goal.strip(),'goal_sha256':D(goal.strip().encode()),'generic_validator_url':doc,'generic_validator_sha256':D(b),'source_lines':{'goal_render_ordered_fields':414,'single_column_also_checks_hidden_runtime_table_order':504,'multi_field_validation_against_orderby_path':530,'catalog_sort_class':1465},'scope':'Generic public validator documents alternatives for how sort state can be evidenced. Identity with the historical backend build and live runtime state are not assumed; no official outcome read.'})
    print(goal.strip())
if __name__=='__main__':main()
