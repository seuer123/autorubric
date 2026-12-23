"""Before inspecting any page: fix v11 transfer readback tests and role sources, with the strict tier reported separately."""
import re
from intake_v13 import HERE, OLD, module,load,save,verify,lock,sc

def freeze():
    verify('source_plan.lock.json');verify('inventory.lock.json')
    save(HERE/'context_protocol.json',{
        'basis':'Same original six fixed IDs, before any substantive inspection of starts or expert values. Primary normalized-tree and multiset tests registered before goals. Report stricter primary separately from conditional v11 reach below.',
        'secondary_144':'Same independent v11 purchase-history test for the same kind of goal: differences limited to wishlist badge lines; every trajectory reaches identical complete dated order-history table before any other evidence is claimed. It checks a shared readback, not backend identity nor detailed purchases necessarily observed across the four.',
        'secondary_491':'Cache-banner-only start differences in ordinary order management are insufficient to infer preexisting order contents, pending order or recipient. Retain only exact/normalized same visible start, and record limitation that the pending order itself may not have been observed in all sources.',
        'other_goals':'No ad-hoc rescue for shifting social feed and voting state, project state or unresolved differences. Fully identical normalized start is a visible initial-state proxy, not a complete target database. Equal action sequences flagged; identical complete observations or source bytes disqualify.',
        'roles':'Emit disjoint support/ and query/ indexes physically separated; source visible objects use same v11 role names. Full Q reference exposure only by the separate post-intake reference script.'})
    lock('context_protocol.lock.json',[HERE/'context_v13.py',HERE/'context_protocol.json',HERE/'source_plan.lock.json',HERE/'inventory.lock.json',OLD/'admit.py',OLD/'facts.py'])

def grade(task, docs, delta, identity):
    if identity['same_across_four']['initial_tree']: return 'same_visible_start_tree','primary',{}
    if not delta: return 'same_normalized_multiset','primary',{}
    if task=='webarena.144':
        # Import archived v11 helper from its own source, using the same fact parser.
        source=module('admit')
        rows={role:source.history_tree(d) for role,d in docs.items()}
        tables=[v['date_bearing_tables'] if v else [] for v in rows.values()]
        only_badges=all(re.match(r"\s*(?:\[\] link 'My Wish List(?: \d+ items?)?'(?:, clickable)?|StaticText '\d+ items?')$",s) for s in delta)
        enough=only_badges and all(len(a)==1 for a in tables) and all(a==tables[0] for a in tables)
        if enough:return 'wishlist_only_and_same_first_dated_history_table','conditional_v11',{'table_evidence':rows}
        return 'different_starts_no_independent_target_state','excluded',{'only_wishlist_delta':only_badges,'table_evidence':rows}
    return 'different_starts_no_independent_target_state','excluded',{}

if __name__=='__main__':freeze()
