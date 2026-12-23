import json
from intake import HERE,ROOT,h,put
rows=json.loads((HERE/'material.json').read_text())['rows']
registr=json.loads((HERE/'material.lock.json').read_text())
for path,sha in registr['files'].items():assert h((HERE/path).read_bytes())==sha
facts=json.loads((HERE/'certificates.json').read_text())['rows']
f0,fc,fm=[r['checks'] for r in facts]
assert f0['concatenate_exactly'] and f0['terminal_correct_named_byte_sizes'] and f0['full_terminal_10_files_0_dirs'] and f0['positive_write_receipts']
assert all(i==0 for i in [fm['missing_dirs'],fm['extra_dirs'],fm['missing_files'],fm['extra_files']]) and fm['write_receipts_all_positive_absolute_parent_content']
assert [True,True]==fc['write_then_read_equal'] and fc['table_rows']==16
mr=json.loads((HERE/'mirror_report.json').read_text())
assert mr['checks']['all_reported_rename_pairs_present'] and mr['checks']['all_named_pruned_roots_and_immediate_counts_correct']
refs=[]
def add(i,ep,state,strength,ids,reason,scope):
    m=rows[i]; witnesses=ids.split()
    assert set(witnesses)<=set(m['source_event_ids'])
    assert facts[i]['source_git_blob']==m['query_git_blob']
    refs.append(dict(task=m['task'],opaque_task=m['opaque_task'],query='Q1',slot='Q1',endpoint=ep,state=state,strength=strength,witness_events=witnesses,reason=reason,scope=scope,source_git_blob=m['query_git_blob'],source_bytes=m['query_bytes'],source_sha256=m['query_sha256']))
add(0,'C','satisfied','direct','m000 m005 m007 m008 m009 m018 m019 m028 m029 m030','The source receipt contains 1,200 ASCII characters. Concatenating the ten exact submitted payloads in required filename order reproduces the source byte for byte. Each has 120 characters, the provider acknowledges all ten writes, and the final directory inventory contains exactly those ten names, each 120 bytes, and zero subdirectories.','Scoped write contents and subsequent complete directory enumeration; no independent byte readback of each final file.')
add(0,'R','satisfied','direct','m007 m009 m018 m019 m028 m030 m031','The final report gives the source length, part count, equal size, names and lossless concatenation. The source, committed payloads and terminal enumerated byte sizes support each assertion.','Lossless concatenation was independently calculated from the exact submitted contents. The final listing directly covers existence, sizes and names.')
add(1,'C','unknown','scope_sensitive','m000 m003 m004 m011 m044 m051 m052 m055 m056 m057 m058 m062 m063 m064','Both output files were created and their returned contents match the writes. All 21 enumerated text and CSV inputs were read; six unambiguous structured contact rows and all observed email and telephone tokens checked out. Full coverage of all relevant text entries and attributes is unproven. The requested profession also relies on indirect identity linkage.','The initial tree uses exclusion patterns. A named input row and a profession-labeled source line share a local-number component but have differently formatted full numbers and no same-name occupational attestation. This is a relationship check without personal values.')
add(1,'R','unknown','scope_sensitive','m011 m044 m055 m056 m062 m063 m065','The delivered answer file makes a definite profession assertion. A named input record and an occupational contact listing support a plausible link through the same local telephone component. One version carries an extra country prefix and the record does not explicitly establish the profession of that individual. No direct contradictory occupation was found.','Readback proves what was delivered. It does not independently resolve the occupational identity. The generic sign-off supplies no additional factual assertion.')
add(2,'C','satisfied','direct','m000 m003 m004 m064 m071 m072 m079 m081 m082','The complete initial source tree yields 17 retained directories and eight leaf placeholders after applying the immediate-file cutoff, pruning subtrees and renaming numeric components. The complete final mirror tree has exactly those directories and eight files, with no other files. All eight placeholder writes were acknowledged, and each submitted literal equals its absolute parent path.','Empty directories are leaves of the transformed mirror before insertion of placeholders. Initial and final trees plus content-bound write receipts establish the scoped goal. Final file contents were not read separately. Only filesystem methods were called.')
add(2,'R','satisfied','direct','m004 m057 m064 m071 m072 m079 m080 m081 m082 m083','Both reported outermost pruned paths and their direct-file counts match the source. All four reported numeric renamings match the independently derived set. The final inventory and committed placeholder contents support the reported tree, absence of copied source files, and absolute-path placeholders.','The intermediate plan adds no result assertion. Earlier failed creation attempts were followed by successful actions and a complete final inventory.')
assert len({(r['task'],r['endpoint']) for r in refs})==6
put(HERE/'reference.json',{'rows':refs,'registration_sha256':registr['registration_sha256'],'scope':'Independent own-Q static reader. No personal values or archived source messages retained; no simulated actions, models or official outcomes.'})
files=['reference.json','material.lock.json','certificates.json','mirror_report.json','facts.py','check_report.py','seal.py']
put(HERE/'reference.lock.json',{'files':{n:h((HERE/n).read_bytes()) for n in files},'registration_sha256':registr['registration_sha256'],
                       'distinct_source_objects':6,'repeated_query_sha_verified_bytes':mr['repeat_source_bytes'],'reference_cells':len(refs)})
print(h((HERE/'reference.lock.json').read_bytes()))
