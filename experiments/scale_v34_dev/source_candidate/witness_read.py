"""Retrieve only locked ALFWorld rows of the turns column, excluding all score/annotation columns."""
from collections import Counter
from inspect_source import HERE,setup,region,dump,fetch_cols,digest
import json,tempfile
from pathlib import Path
import re

def emit(clean):
    out=[]
    for role,evs in clean.items():
        print(role,type(evs),len(evs))
        z=evs if isinstance(evs,list) else list(evs)
        for ix,e in enumerate(z[:3]):
            if isinstance(e,dict):
                print(ix,'keys',list(e),'types',{k:type(v).__name__ for k,v in e.items()},'role=',e.get('role'))
                for k in ('observation','action','command','env_response','feedback'):
                    if k in e: print(k,repr(e[k])[:250])
            elif isinstance(e,list):print('inner list',len(e),[type(a).__name__ for a in e[:3]])
    return out

def load(consume):
    roster=json.loads((HERE/'witness.lock.json').read_bytes())
    assert digest((HERE/'witness.lock.json').read_bytes())=='b6e82c8a1e884af40dbcaf5ce68312312317391385d11467239a5979d0195e37'
    rows=roster['selected']
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        p=Path(tmp)/'witness.parquet';c,f,cols,foot=setup(p)
        groups=c.execute("select row_group_id,row_group_num_rows from parquet_metadata(?) where path_in_schema='turns' order by row_group_id",[str(p)]).fetchall()
        start=0; ids=[r['row'] for r in rows];needs=set()
        for group,n in groups:
            if any(start<=ix<start+n for ix in ids):needs.add(group)
            start+=n
        spans=fetch_cols(p,c,f,['turns'],needs)
        data=c.execute('select file_row_number,turns from read_parquet(?,file_row_number=true) where file_row_number in ('+','.join('?' for _ in ids)+') order by file_row_number',[str(p),*ids]).fetchall()
        assert [n for n,_ in data]==ids
        arr={r['role']:json.loads(data[i][1]) for i,r in enumerate(rows)}
        result=consume(arr)
        dump(HERE/'read_scope.json',{'turn_column_ranges':spans,'row_group_ids':sorted(needs),'only_decoded_rows':ids,'no_other_semantic_columns':True,'row_group_counts':groups,'whole_source':False})
        c.close();f.close()
    return result
if __name__=='__main__':load(emit)
