"""Fetch only data files from the fixed MLX model revision and validate hashes."""
from pathlib import Path
from urllib.request import urlopen
from hashlib import sha256, sha1
from concurrent.futures import ThreadPoolExecutor
import json,time
ROOT=Path(__file__).resolve().parent
MODEL='mlx-community/Qwen3-1.7B-4bit'
REV='3b1b1768f8f8cf8351c712464f906e86c2b8269e'
def fetch(r):
    name=r['rfilename']
    if name not in {'config.json','merges.txt','model.safetensors','model.safetensors.index.json','tokenizer.json','tokenizer_config.json','vocab.json','added_tokens.json','special_tokens_map.json'}:return
    p=ROOT/'private'/'model'/name
    p.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(5):
        tmp=p.with_suffix('.part'+p.suffix)
        try:
            if not p.exists():
                with urlopen(f'https://huggingface.co/{MODEL}/resolve/{REV}/{name}',timeout=45) as inp,tmp.open('wb') as out:
                    while data:=inp.read(2**20):out.write(data)
            f=p if p.exists() else tmp
            with f.open('rb') as stream:
                h=sha256() if 'lfs'in r else sha1(f"blob {r['size']}\0".encode())
                while data:=stream.read(2**20):h.update(data)
            assert h.hexdigest()==(r['lfs']['sha256'] if 'lfs'in r else r['blobId'])
            if f!=p:f.rename(p)
            print(name,p.stat().st_size,flush=True)
            return
        except Exception as e:
            print(name,type(e).__name__,flush=True)
            if attempt==4:raise
            time.sleep(2)
if __name__=='__main__':
    with ThreadPoolExecutor(5) as pool:list(pool.map(fetch,json.loads((ROOT/'model.json').read_bytes())['files']))
