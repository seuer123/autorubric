"""Describe recorded-evidence support by visible-text clipping in this audit."""

from collections import Counter, defaultdict

from finish import HERE, digest, read, seal


def run():
    manifest=HERE/'query/manifest.json'
    observations=HERE/'calibration_results.json'
    query={r['task']:r for r in read(manifest)['rows']}
    counts=defaultdict(Counter)
    rows=[]
    for r in read(observations)['rows']:
        q=query[r['task']]
        if q['status']!='ready':
            continue
        view=read(HERE/'query'/q['packet'])
        clipped=any(isinstance(item.get('text'),dict) for item in view['events'])
        key='clipped_visible_text' if clipped else 'no_clipped_visible_text'
        counts[key][r['recorded_trace_support']]+=1
        rows.append({'task':r['task'],'visible_text_clipped':clipped,'withheld_event_texts':view['stats']['withheld_event_texts'],
                     'reference_correctness':r['reference_correctness'],'recorded_trace_support':r['recorded_trace_support']})
    out={'summary':{k:dict(v) for k,v in counts.items()},'rows':rows,
         'files':{str(p.relative_to(HERE)):digest(p) for p in (manifest,observations)},
         'scope':'Descriptive co-occurrence of packet clipping and verdicts. It does not establish a clipping effect.'}
    seal(HERE/'projection_counts.json',out)
    print(out['summary'],flush=True)


if __name__=='__main__':
    run()
