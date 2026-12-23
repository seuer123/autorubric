"""Keep environment text and documented public household actions; drop environment win banners, reasoning and score fields."""
from witness_read import load,HERE,dump,digest
import re
def project(records):
    projections={}
    for role,events in records.items():
        public=[]
        for e in events:
            source=e['role'];t=e['content'].strip();ix=e['turn_index']
            if source=='agent':
                lines=[line.strip().lstrip('> ').strip() for line in t.splitlines()]
                safe=[line for line in lines if re.fullmatch(r'(?i)(?:look|inventory|examine|go to|take|put|move|open|close|use|clean|heat|cool|slice)(?: [a-z0-9 /-]+)?',line)]
                public.append({'event':ix,'speaker':'agent','action':safe[0] if len(safe)==1 else None})
            elif source=='environment':
                clean=[line for line in t.splitlines() if not re.search(r'(?i)\b(score|won|reward|victory|lost the game|congratulations|points)\b',line)]
                public.append({'event':ix,'speaker':source,'observation':'\n'.join(clean)})
        projections[role]=public
    dump(HERE/'witness_projection.json',projections)
    for role,z in projections.items():
        print(role,len(z),repr(z[0])[:1150]);print([(x['event'],x.get('action') or x.get('observation','')[:115]) for x in z[1:9]]);print('tail',[(x['event'],x.get('action') or x.get('observation','')[:135]) for x in z[-5:]])
if __name__=='__main__':load(project)
