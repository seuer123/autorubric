"""Offline evidence deletion and wrong-object controls on copies; no regrading."""
from copy import deepcopy
import sys
from audit import HERE,MATERIAL,main,put,read,registry,scan,sha256

def verify(create):
    main(False)
    def readq(st,t):return read(MATERIAL[st]/'visible'/t/'Q1.json')
    file=readq('formal','webarena.555')
    product=readq('v11','webarena.698')
    def kinds(doc):return [w['kind'] for w in scan(doc)['witnesses']]
    wrong_file=deepcopy(file)
    for z in wrong_file['steps'][10:]:z['url']=z['url'].replace('/byteblaze/gimmiethat.space/','/different/project/')
    assert 'file_created' in kinds(file) and 'file_created' not in kinds(wrong_file)
    banner=deepcopy(file)
    for z in banner['steps']:z['axtree']=z['axtree'].replace('The file has been successfully created.','')
    assert 'file_created' not in kinds(banner) and 'directory_created' in kinds(banner)
    stale=deepcopy(product)
    for z in stale['steps'][:8]:z['axtree']+="\nStaticText 'You saved the product.'"
    assert 'product_saved' in kinds(product) and 'product_saved' not in kinds(stale)
    wrong=deepcopy(product)
    for z in wrong['steps'][8:]:z['axtree']=z['axtree'].replace('Lelelumon Yoga Mat','Different catalog object')
    assert 'product_saved' not in kinds(wrong) and 'unbound_product_save_banner' in kinds(wrong)
    receipts={'real_controls':{'v6_price_rule_validation':'rule_save_blocked','v6_forum_rate_limit':'forum_submit_blocked','v11_forum_publication':'forum_post_observed'},
              'synthetic_controls_on_in_memory_copies':{'same_filename_different_project_identifies_no_matching_file':True,
              'click_without_new_file_banner_not_identified_as_confirmed_file':True,'stale_toast_not_identified_as_new_product_save':True,
              'different_product_name_and_sku_on_post_save_form_not_bound_to_prior_object':True},'changed_historical_material':False}
    put('controls.json',receipts,create)
    source=['audit.py','verify.py','cases.json','controls.json','summary.json','README.md']
    put('delivery.lock.json',{'stage':'Retrospective two positive cases and three matched controls, no inference or source action.',
          'files':{k:sha256((HERE/k).read_bytes()).hexdigest() for k in source},
          'read_provenance_sha256':dict(sorted(registry.items()))},create)
    print('Replayed 2 positives, 3 real controls, 4 deletion/mismatch controls; delivery SHA256',sha256((HERE/'delivery.lock.json').read_bytes()).hexdigest())
if __name__=='__main__':verify('--create' in sys.argv)
