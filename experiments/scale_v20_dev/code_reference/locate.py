from range_io import ranged,rows
from survey import *
from concurrent.futures import ThreadPoolExecutor
import re
T='sympy__sympy-11897'
def run():
    o=rows[0]['objects'][0];step=131072
    mid=10_674_014//step
    # The earlier 65,536-byte header probes placed later SymPy IDs near 10.7MB.
    order=[mid-j for j in range(35)]
    scanned=[]
    for batch in range(0,len(order),4):
        indices=order[batch:batch+4]
        with ThreadPoolExecutor(max_workers=len(indices)) as pool:
            reads=list(pool.map(lambda n:ranged(o,n*step,min(o['size']-1,(n+1)*step-1)),indices))
        for k,b in zip(indices,reads):
            lo=k*step; scan={'offset':lo,'bytes':len(b),'sha256':sha(b)};scanned.append(scan)
            for m in re.finditer(rb'"instance_id"\s*:\s*"sympy__sympy-11897"',b):
                left=b.rfind(b'\n',0,m.start())+1;right=b.find(b'\n',m.end())
                assert (left>0 or b[:1]==b'{') and b[left:left+1]==b'{'
                if right<0:
                    absolute=lo+left; chunks=[b[left:]]; next_start=lo+len(b)
                    while next_start-absolute<1_048_576:
                        block=ranged(o,next_start,min(next_start+step-1,o['size']-1)); stop=block.find(b'\n')
                        if stop>=0:
                            chunks.append(block[:stop]);right=next_start+stop-lo;break
                        chunks.append(block);next_start+=len(block)
                    assert right>0;item=b''.join(chunks)
                else:item=b[left:right]
                d=json.loads(item);assert d['instance_id']==T
                print('bound',lo+left,lo+right-1,len(item),'prediction keys',list(d),'patch',sha(d['model_patch'].encode()),flush=True)
                info={'object':o,'start':lo+left,'stop':lo+right-1,'record_sha256':sha(item),'search_note':'Located by target instance_id in bounded SHA-checked contiguous range windows; offsets listed cover inspected windows up to detection, final record re-read separately.','inspected_windows':scanned}
                (H/'prediction_location.json').write_text(json.dumps(info,indent=2)+'\n');return
    raise ValueError('target was not located in bounded search')
if __name__=='__main__': run()
