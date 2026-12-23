"""All-417 bound using only required-application cardinalities. No trace files accessed."""
from collections import Counter,defaultdict
from public_fields import HERE,PRIOR,source_bundle,central,constants,plan,seal,D
import json,re
NUM=re.compile(rb'"num_apps"\s*:\s*(\d+)\s*[,}]')
def summarize(rows):
    grouped=defaultdict(list)
    for t,n in rows.items():grouped[t.split('_')[0]].append(n)
    ones=[t for t,n in rows.items() if n==1]
    return dict(task_ids=len(rows),generators=len(grouped),single_app_task_ids=len(ones),
                generators_with_any_single_app=sum(1 in v for v in grouped.values()),
                generators_with_only_single_app_variants_among_these_rows=sum(all(n==1 for n in v) for v in grouped.values()),
                required_app_count_histogram=dict(sorted(Counter(rows.values()).items())),
                single_app_variant_count_per_generator_histogram=dict(sorted(Counter(sum(n==1 for n in v) for v in grouped.values()).items())))
def run():
    assert D((HERE/'scope_extension.lock.json').read_bytes())=='fccd7569a22427e43aeaf057716b3263140c136c7cae664ea87e4bfbd59a918b'
    fixed=plan();fids=set(fixed['representative_variant'].values());fgens=set(fixed['generator_order'])
    population=set(json.loads((PRIOR/'appworld_metadata.json').read_bytes())['four_nonempty_native_file_pairs'])
    src,blob=source_bundle();values={}
    with central(blob,constants()) as z:
        for member in z.infolist():
            a=re.search(r'(?:^|/)tasks/([0-9a-f]{7}_[1-9]+)/ground_truth/metadata\.json$',member.filename)
            if a and a[1] in population:
                assert a[1] not in values and member.file_size<8192
                sidecar=z.read(member); matches=NUM.findall(sidecar);assert len(matches)==1
                values[a[1]]=int(matches[0])
    assert set(values)==population and len(population)==417
    sel=lambda pred:{t:k for t,k in values.items() if pred(t)}
    splits={'all_417':values,'fixed_twelve_representatives':sel(lambda t:t in fids),'all_variants_of_fixed_12_generators':sel(lambda t:t.split('_')[0] in fgens),
            'other_variants_of_fixed_12_generators':sel(lambda t:t not in fids and t.split('_')[0] in fgens),
            'remaining_127_whole_generators':sel(lambda t:t.split('_')[0] not in fgens),'remaining_405_variants':sel(lambda t:t not in fids)}
    p=json.loads((HERE/'public_fields.json').read_bytes())['projection']
    assert all(p[t]['allowed_scalar_values']['num_apps']==values[t] for t in fids)
    result={k:summarize(v) for k,v in splits.items()}
    seal('population_bound.json',dict(official_data_sha256=D(blob),source=src,field='ground_truth/metadata.json -> num_apps (counts only)',scope_extension_sha256=D((HERE/'scope_extension.lock.json').read_bytes()),groups=result,
         nonpublic_behavior_reads_outside_12=0,new_trace_reads_for_population_bound=0,
         interpretation='Exact counts of one required business app. Whether that app is Amazon or the workflow is ordinary shopping is not identified. Number of independent families and eligible endpoint classes remains unknown.'))
    print([(k,v['single_app_task_ids'],v['generators_with_any_single_app']) for k,v in result.items()])
if __name__=='__main__':run()
