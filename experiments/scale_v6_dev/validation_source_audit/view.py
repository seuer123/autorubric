"""Readable local view of source packets. No external I/O."""
import sys
from material import material
for num in map(int,sys.argv[1:]):
 r,d=material(num);print('\nCASE',num)
 for e in d['query']['events']:
  if 'tool' not in e:
   print(e['id'],e['role'],e.get('text',''))
  elif e['role']=='assistant' and not e['tool'].startswith(('get','find','search','think','calculate','list')):
   print(e['id'],e['tool'],e['arguments'])
