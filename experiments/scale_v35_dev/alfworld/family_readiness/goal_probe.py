"""Compare fixture directory names to six previously exposed goals; no archive member opened."""
import io,json,re,struct,zipfile
from collections import defaultdict
from catalog import HERE,SIG,SIZE,range_,frozen

def main():
    source=json.loads((HERE/'sources.json').read_bytes());meta=source['public_fixture_catalog'];directory,eocd=[range_(r['start'],r['start']+r['bytes']-1) for r in meta['retrieved_ranges']];assert [SIG(v) for v in [directory,eocd]]==[r['sha256'] for r in meta['retrieved_ranges']];end=eocd[:16]+struct.pack('<I',0)+eocd[20:]
    admission=HERE.parent/'intake/admission.json';lock=json.loads((HERE.parent/'intake/material.lock.json').read_bytes());assert SIG(admission.read_bytes())==lock['files']['admission.json'];opened=json.loads(admission.read_bytes())['tasks'];rows=[];files=defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(directory+end)) as z:
        for info in z.infolist():
            p=info.filename.split('/');
            if len(p)==5 and p[:2]==['json_2.1.1','valid_unseen'] and p[-1].endswith('.tw-pddl'):files[p[2].split('-')[0]].append(info.filename)
    for task in opened:
        k,seed=task['task'].split('__');cls=next(c for c in files if 'ALFWorld'+c.replace('_',' ').title().replace(' ','')+'Unseen'==k);names=sorted(files[cls]);assert len(names)==next(r['files'] for r in meta['filtered_class_split_groups'] if r['split']=='valid_unseen' and r['class']==cls)
        goal=task['goal'];tok=set(re.findall('[a-z]+',goal.lower()));routes={}
        for name,position in [('ordinary_test_after_split_change',0),('ordinary_before_split_change',int(seed)%len(names))]:
            path=names[position];tokens=path.split('/')[2].split('-');assert tokens[0]==cls and len(tokens)>=5;components=[x.lower() for x in tokens[1:-1] if x.lower() not in ('none','')];assert components
            routes[name]={'zero_based_index':position,'fixture_relative_path_sha256':SIG(path.encode()),'object_destination_tokens':components,'tokens_present_in_goal':[t in tok for t in components],'exact_lexical_observation':'all_descriptor_tokens_found' if all(t in tok for t in components) else 'one_or_more_descriptor_tokens_absent'}
        rows.append({'task':task['task'],'published_goal':goal,'routes':routes})
    d={'source_catalog_sha256':SIG((HERE/'sources.json').read_bytes()),'six_open_goals_sha256':SIG(admission.read_bytes()),'scope':'Compared object/destination tokens from the two source-defined path selections to six released goals using case-insensitive whole words; excludes the scene number and None. No episode, PDDL, goal state, or evaluator opened. Equal tokens cannot identify a unique room/trial; mismatches require checking aliases.', 'rows':rows}
    frozen(HERE/'goal_checks.json',d);print([(r['task'].split('__')[0],[(k,v['object_destination_tokens'],v['tokens_present_in_goal']) for k,v in r['routes'].items()]) for r in rows]);
if __name__=='__main__':main()
