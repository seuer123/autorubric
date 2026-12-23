"""Static range-only metadata probe. Downloaded archive payload is never interpreted as code or a page."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json,math,os,re,subprocess,tarfile,tempfile,time
from pathlib import Path

HERE=Path(__file__).resolve().parent
SIZE=4628981760
MIB=1024*1024
TARGET='uitars15_7b/webvoyager/Allrecipes--0/rollout_0/step_12.jpg'
REV='a1988309ad184ba2f6760e374edddc7c16414904'
URL='https://huggingface.co/datasets/KailaiChen/hybridwebagent-baseline-trajectories/resolve/'+REV+'/trajectories/uitars15_7b__webvoyager.tar'
def windows():
    return [((2*i+1)*SIZE//32//512*512,MIB) for i in range(16)]
def parse(raw,start):
    out=[]
    for offset in range(0,len(raw)-511,512):
        block=raw[offset:offset+512]
        if block[257:262]!=b'ustar':continue
        try:h=tarfile.TarInfo.frombuf(block,'utf8','strict')
        except (tarfile.HeaderError,UnicodeError):continue
        fields=h.name.split('/')
        if fields[:2]!=['uitars15_7b','webvoyager'] or len(fields)<3:continue
        out.append({'offset':start+offset,'size':h.size,'task':fields[2],
                    'target':h.name==TARGET,'header_sha256':sha256(block).hexdigest(),
                    'type':h.type.hex(),'name_sha256':sha256(h.name.encode()).hexdigest()})
    return out
def fetch(span,cache,proxy):
    off,n=span;end=off+n-1
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp);data=p/'block';meta=p/'headers'
        cmd=['curl','--silent','--show-error','--fail','--location','--max-time','22','--max-filesize',str(n),'--range',f'{off}-{end}','--dump-header',str(meta),'--output',str(data)]
        if proxy:cmd+=['--proxy',proxy]
        cp=subprocess.run([*cmd,URL+f'?probe=trv19-{off}-{end}'],capture_output=True)
        hdr=meta.read_text() if meta.exists() else ''
        ranges=re.findall(r'^content-range:\s*([^\r\n]+)',hdr,re.I|re.M);status=re.findall(r'^HTTP/\S+ (\d+)',hdr,re.M)
        raw=data.read_bytes() if data.exists() else b''
        record={'start':off,'requested_bytes':n,'received_bytes':len(raw),'curl_code':cp.returncode,'http_status':int(status[-1]) if status else None,'content_range':ranges[-1] if ranges else None}
        valid=cp.returncode==0 and len(raw)==n and record['http_status']==206 and record['content_range']==f'bytes {off}-{end}/{SIZE}'
        record['validated_range']=valid
        if valid:
            record['range_sha256']=sha256(raw).hexdigest();hits=parse(raw,off)
            record['headers']=hits
            for hit in hits:
                pos=hit['offset']-off
                (cache/(str(hit['offset'])+'.bin')).write_bytes(raw[pos:pos+512])
                if hit['target'] and pos+512+hit['size']<=len(raw):(cache/'target.jpg').write_bytes(raw[pos+512:pos+512+hit['size']])
        return record
def save(p,obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True)+'\n')
def saved_header(pos):
    loose=HERE/'headers'/(str(pos)+'.bin')
    if loose.exists():
        return loose.read_bytes()
    import gzip,struct
    packed=gzip.decompress((HERE/'headers.pack.gz').read_bytes())
    return next(header for where,header in struct.iter_unpack('>Q512s',packed) if where==pos)

def verify():
    p=json.loads((HERE/'ranges.json').read_bytes());cache=HERE/'headers'
    rows=p['rows'];assert [(r['start'],r['requested_bytes']) for r in rows[:16]]==windows()
    assert len(rows)==len({r['start'] for r in rows}) and sum(r['requested_bytes'] for r in rows)<=24*MIB
    allhits=[]
    for r in rows:
        for h in r.get('headers',[]):
            pos=h['offset'];blob=saved_header(pos)
            assert parse(blob,pos)==[h] and r['start']<=pos<r['start']+r['requested_bytes']
            allhits.append(h)
    print('ranges',len(rows),'validated',sum(r['validated_range'] for r in rows),'payload',sum(r['received_bytes'] for r in rows),'headers',len(allhits),'groups',len({h['task'] for h in allhits}),'target',sum(h['target'] for h in allhits))
    print([(r['start'],sorted({h['task'] for h in r.get('headers',[])})) for r in rows])
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--network',action='store_true');ap.add_argument('--proxy');a=ap.parse_args()
    if a.network:
        if (HERE/'ranges.json').exists():raise SystemExit('Existing result; offline verify only.')
        cache=HERE/'headers';cache.mkdir(exist_ok=True)
        with ThreadPoolExecutor(max_workers=8) as ex:rows=list(ex.map(lambda sp:fetch(sp,cache,a.proxy),windows()))
        save(HERE/'ranges.json',{'revision':REV,'archive_bytes':SIZE,'origin':URL,'target':TARGET,'rows':rows})
    verify()
