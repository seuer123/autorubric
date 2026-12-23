"""Materialize only release-pinned KB bytes and two public prompt components in a user-selected cache."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import local
from urllib.parse import quote
import requests
from retrieve import BANK, GENERAL, HERE, REV, read, sha

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--cache',type=Path,required=True);parser.add_argument('--proxy')
    parser.add_argument('--workers',type=int,default=8)
    args=parser.parse_args();assert 1<=args.workers<=16
    rows=read(HERE/'corpus_manifest.json')['files']
    extra=read(BANK/'generic_policy_source.json')['source_components']
    wanted=[(r['path'],r['sha256']) for r in rows]+[(str(GENERAL/e['component']),e['sha256']) for e in extra]
    local_state=local()
    def one(pair):
        name,wanted_sha=pair;p=args.cache/name
        if p.exists() and sha(p.read_bytes())==wanted_sha:return 0
        if not hasattr(local_state,'session'):
            local_state.session=requests.Session()
            if args.proxy:local_state.session.proxies['https']=args.proxy
        url=f'https://raw.githubusercontent.com/sierra-research/tau2-bench/{REV}/'+quote(name,safe='/')
        for attempt in range(3):
            try:
                r=local_state.session.get(url,timeout=(8,20));r.raise_for_status()
                assert sha(r.content)==wanted_sha
                p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(r.content);return len(r.content)
            except (requests.RequestException,AssertionError):
                if attempt==2:raise
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        transferred=sum(pool.map(one,wanted))
    print(f'Verified {len(rows)} release documents and {len(extra)} public components. Newly cached {transferred} source bytes.')
if __name__=='__main__':main()
