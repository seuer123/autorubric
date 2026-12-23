"""Post-census conservative check: count identity corroboration of already-proposed overlaps."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import re
from catalog import HERE,load,save,old_profile,get,release_root,Document,protected,digest
def main():
    idx=load(HERE/'inventory.json');checks=[]; fetched={};cached={}
    for dm in ('airline','retail'):
        old,_,oldmeta=old_profile(dm);cached[dm]=oldmeta['bytes']
        proposals={r['task']:r for r in idx['tasks'] if r['domain']==dm and r['matched_used_id'] is not None}
        url=release_root+dm+'/tasks.json';raw=get(url);d=Document(raw);fetched[url]=len(raw)
        src=load(HERE/'sources.json')['receipts'][url];assert digest(raw)==src['sha256']
        for seg in d.array((0,len(raw))):
            fs=d.fields(seg[0]);t=str(d.scalar(fs['id']))
            if t not in proposals:continue
            assert not protected(dm,t)
            pr=proposals[t];who=pr['matched_used_id'];w,name=old[who]
            # Search only known/observable identity words, in the author-supplied known_info.
            # Direct bytes used for tests, no held record or expected actions are instantiated.
            sc=d.fields(fs['user_scenario'][0]);ins=d.fields(sc['instructions'][0]);v=ins['known_info']
            literal=d.raw[v[0]:v[1]].lower(); tokens=set(x.decode('ascii') for x in re.findall(rb'[a-z]+',literal))
            nameparts=[s for s in name if s.isalpha() and len(s)>=2]
            competitor=[o for o,(_,parts) in old.items() if len([s for s in parts if s.isalpha() and len(s)>=2])>=2 and {s for s in parts if s.isalpha() and len(s)>=2} <= tokens]
            same=len(nameparts)>=2 and set(nameparts)<=tokens
            checks.append({'domain':dm,'new_id':t,'proposed_old_id':who,'same_old_full_synthetic_name_in_new_known_info':same,
                       'distinct_old_full_name_mentions':len(competitor),'sole_old_named_identity_is_proposed':same and len(competitor)==1,
                       'legacy_given_surname_also_present_in_its_instruction':set(nameparts)<=set(w),
                       'qualified_roles':pr['role_verification']=='verified_4S2Q','status':'matched_named_identity_plus_public_signature' if same and len(competitor)==1 and set(nameparts)<=set(w) else 'signature_only_do_not_treat_as_identity_certain'})
    by={}
    for dm in ['airline','retail','both']:
        rr=[r for r in checks if dm=='both' or dm==r['domain']];strict=[r for r in rr if r['status']=='matched_named_identity_plus_public_signature']
        by[dm]={'primary_unique_phrase_matches':len(rr),'name_corroborated':len(strict),'distinct_corroborated_old_ids':len({(r['domain'],r['proposed_old_id']) for r in strict}),
          'also_pass_individual_4S2Q':sum(r['qualified_roles'] for r in strict),
          'old_families_after_both_checks':sorted({q['matched_prior_family'] for q in idx['tasks'] for r in strict if r['domain']==q['domain'] and r['new_id']==q['task'] and r['qualified_roles'] and q['matched_prior_family']}),
          'weak_signatures_only':len(rr)-len(strict),
          'name_corroborated_reindexed':sum(r['new_id']!=r['proposed_old_id'] for r in strict)}
    out={'stage':'Additional, conservative post-census sensitivity only. Primary predeclared phrases may repeat inside one subset of a shared template across domains or unexamined held tasks, especially where IDs have been permuted. Retain every original candidate and limit claims to the corroborated subset when exact identities matter. No newly promoted tasks, no fresh-family claim.','supplemental_selector':'For proposed pairs only, find given+surname of old synthetic user_id as separate words in new known_info, ensure those words occur in the old instruction and no different readable old full synthetic name is present. Only booleans/counts, ID pairs and hashes retained. When true, independent full-name evidence plus matching business phrases supports common scene lineage, not exact equality of all scripted conditions.','by_domain':by,'rows':checks,'additional_successful_public_bytes':sum(fetched.values()),'old_cache_unique_bytes_scanned_again':sum(cached.values()),'candidate_filter':'No new task or fallback was selected.'}
    save('identity_sensitivity.json',out)
    print(by)
if __name__=='__main__':main()
