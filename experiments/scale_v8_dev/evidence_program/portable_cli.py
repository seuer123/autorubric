"""Portable fail-closed compiler or pure interpreter, printing JSON to stdout."""
import argparse,json
from pathlib import Path
from safe_compile import compile_checked
from corrected import run
def main():
 p=argparse.ArgumentParser();subs=p.add_subparsers(dest='cmd',required=True)
 c=subs.add_parser('compile');c.add_argument('material',type=Path);c.add_argument('--selected',nargs='*',default=[]);c.add_argument('--cross',action='store_true')
 r=subs.add_parser('run');r.add_argument('program',type=Path);r.add_argument('query',type=Path)
 a=p.parse_args()
 if a.cmd=='run':
  q=json.loads(a.query.read_bytes());result=run(json.loads(a.program.read_bytes()),q.get('query',q)['events'])
 else:
  m=json.loads(a.material.read_bytes());by={s['trajectory_id']:s for s in m['support_pool']}
  if len(a.selected) not in (0,2) or len(set(a.selected))!=len(a.selected):p.error('Select zero or two distinct Support IDs')
  result=compile_checked(m['policy'],m['endpoints'],[by[k] for k in a.selected],a.cross)
 print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
