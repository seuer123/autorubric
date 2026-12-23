"""Anonymous HEAD only for the proposed role objects. Never issues a GET."""
import concurrent.futures
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen, HTTPRedirectHandler, build_opener
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
REV='f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f'
class NoFollow(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None

def check(item):
    task,slot,entry=item
    url='https://huggingface.co/datasets/internlm/WildClawBench-Trajectories/resolve/'+REV+'/'+quote(entry['rfilename'])
    op=build_opener(NoFollow)
    try:
        response=op.open(Request(url,method='HEAD',headers={'User-Agent':'pinned-head-no-body'}),timeout=25)
    except HTTPError as err:
        response=err
    with response as resp:
        h=resp.headers
        digest=(h.get('x-linked-etag') or h.get('ETag') or '').strip('"')
        return {'task':task,'slot':slot,'status':resp.status,'git_commit_header':h.get('x-repo-commit'),
                'etag_matches_git_blob':digest==entry['blobId'],'redirect_issued':bool(h.get('Location')),
                'body_bytes_read':0}
if __name__=='__main__':
    idx=json.loads((HERE/'index.json').read_bytes())
    candidates=[(r['task_id'],slot,entry) for r in idx['candidate_rows'] if r['included_in_proposed_four'] for slot,entry in r['proposed_roles'].items()]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        rows=list(pool.map(check,candidates))
    print(json.dumps({'rows':rows},indent=2))
