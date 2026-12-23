"""Post-hoc diagnostic of raw answers rejected for citing a field instead of an event ID; no rescoring."""
from run import *
def diagnose():
    verify('predictions')
    cells=[]
    for r in load(H/'predictions.json')['rows']:
        h=r['hash'];inp=load(H/'score_inputs'/(h+'.json'))
        invalids=[]
        for p in sorted((H/'attempts/score'/h).glob('*.json')):
            a=load(p)
            if a['status']!='failed':continue
            try:
                doc=json.loads(a['raw_answer']);row,=doc['judgments'];old=row['evidence']
                if 'submitted_patch' not in old:continue
                row['evidence']=[i for i in old if i!='submitted_patch']
                # Only accepted if stripping just this one shared pseudo-ID exactly restores v14 validation.
                fixed=wk.checked_obj(json.dumps(doc),'score',inp)
                invalids.append({'attempt':p.stem,'raw_sha256':hashlib.sha256(a['raw_answer'].encode()).hexdigest(),'parsed_state':row['state'],'surviving_ids':row['evidence'],'rejected_reference':'submitted_patch'})
            except (ValueError,KeyError,TypeError):continue
        if invalids:cells.append({'task':r['task'],'query':r['query'],'arm':r['arm'],'strict_state':r['state'],'otherwise_valid_raw_answers':invalids})
    save(H/'format_audit.json',{'scope':'Descriptive secondary reading of originally rejected first/second responses. Never modifies accepted forecasts or increases official/evidence-bound primary denominators. No new model calls. Added after observing schema error, before reading verdict values of rejected attempts.','cells':cells})
    return cells
if __name__=='__main__':print(diagnose())
