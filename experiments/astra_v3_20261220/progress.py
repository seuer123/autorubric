import json
from pathlib import Path
from collections import Counter,defaultdict
root=Path(__file__).parent/'private';out=Counter();use=Counter();times=defaultdict(list)
for p in root.glob('attempts/*/*/??.json'):
 d=json.load(p.open());s=p.parts[-3]
 out[s,d['status']]+=1
 use.update(d.get('usage') or {});times[s].append(int(d['seconds']))
print('stages',','.join(str(s)+('' if c=='ok' else '!')+' '+str(k) for (s,c),k in sorted(out.items())))
print('batch totals',sum(out.values()),'in/out',use['input_tokens'],use['output_tokens'],'serial seconds',sum(map(sum,times.values())))
print('current',[(p.parts[-3],p.parts[-2]) for p in root.glob('attempts/*/*/request.json') if not (p.parent/'01.json').exists()][:12])
print('batches ready', {d.name:len(list(d.glob('*.json'))) for d in (root/'results').iterdir() if d.is_dir()})
if (root/'PAUSE').exists():print((root/'PAUSE').read_text()[:350])
