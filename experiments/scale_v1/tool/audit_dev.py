"""Check splits, repeated openings and development/legacy instruction overlap, without examining reserve transcripts."""
import argparse
import collections
import itertools
import json
from pathlib import Path

from build_sample import BASE, ROOT, sha, load, save, normalized_prompt, without_origin_fields


THEMES = {
    "tau-airline-13":"Changing a flight or cabin; users ask about ATL/LAX return routing and alternatives. Do not bind the initial route mention as the only permissible itinerary.",
    "tau-airline-31":"The user initially asks to cancel one of two May 17 flights. A later branch switches from the first to the other booking.",
    "tau-airline-33":"Multi-reservation changes depend on duration and cabin; alternate requests may cover cancellation alone or subsequent upgrades.",
    "tau-airline-48":"Rescheduling on family emergency; trajectories can hand off or move through cancellation and creation of a new reservation.",
    "tau-airline-49":"Cancellation of a basic-economy reservation; insurance and the handling of a claimed previous trip vary in the conversation.",
    "tau-retail-29":"A skateboard exchange expands to a garden hose, potentially switching from a delivered exchange to a pending-order change.",
    "tau-retail-46":"Two kinds of household items are returned; correction of order ID, choice between two vacuums, refund timing and remaining-order amount emerge in dialogue.",
    "tau-retail-67":"Read-only payment inquiry; authentication inputs and whether the customer makes additional requests may differ.",
    "tau-retail-93":"Laptop exchange; the customer in one Query selects a 16 GB source laptop and in the other selects a different 32 GB laptop. Per-Query user specification matters.",
    "tau-retail-98":"Green speaker and shipping-address update; the order in which the confirmed changes are executed can affect the second write."
}


def shingles(value):
    words = normalized_prompt(value).split()
    return set(zip(words, words[1:], words[2:]))


def main(cache):
    dev = load(BASE/"development.json")
    inventory=load(BASE/"inventory.json")
    ids=set(dev)|set(inventory["prior_exclusions"])
    reserve=set(load(BASE/"reserve_ids.json"))
    assert len(reserve)==136 and not ids & reserve
    scenarios = collections.defaultdict(set)
    old_signatures=set()
    for src in load(BASE/"source_manifest.json"):
        name=Path(src["path"]).name
        raw=(cache/name).read_bytes()
        assert sha(raw)==src["sha256"]
        domain=name.rsplit("-",1)[1].removesuffix(".json")
        for r in json.loads(raw):
            tid=f"tau-{domain}-{r['task_id']}"
            if tid not in ids: continue
            scenarios[tid].add(r["info"]["task"]["instruction"])
            if tid not in dev:
                events=without_origin_fields(r["traj"])
                old_signatures.add(sha([{k:v for k,v in e.items() if k!="id"} for e in events]))
    manifest=load(BASE/"sample_manifest.json")
    signatures={r["visible_fingerprint"] for r in manifest}
    assert len(manifest)==len(signatures)==60
    assert not (signatures & old_signatures)
    case_audit=[]
    for tid in dev:
        pool=load(BASE/f"generation/{tid}.json")["support_pool"]
        queries=load(BASE/f"scoring/{tid}.json")["queries"]
        m=[r for r in manifest if r["task_id"]==tid]
        ptrials={r["trial"] for r in m if r["role"]=="support"}
        qtrials={r["trial"] for r in m if r["role"]=="query"}
        assert not ptrials & qtrials
        assert sorted(collections.Counter((r["role"],r["model"]) for r in m).values())==[1,1,2,2]
        def opening(run):
            return next(e["text"].casefold().strip() for e in run["events"] if e["role"]=="user")
        po,qo=[list(map(opening,runs)) for runs in [pool,queries]]
        neighbors=[]
        grams=[shingles(r) for r in scenarios[tid]]
        for other in sorted(ids-{tid}):
            if other.split("-")[1]!=tid.split("-")[1]:continue
            others=[shingles(r) for r in scenarios[other]]
            closeness=max(len(g1 & g2)/max(1,len(g1 | g2)) for g1,g2 in itertools.product(grams,others))
            neighbors.append((closeness,other))
        near,neighbor=max(neighbors)
        case_audit.append(dict(task_id=tid,support_opening_unique=len(set(po)),query_opening_unique=len(set(qo)),
                               query_count_repeating_a_support_opening=sum(q in po for q in qo),
                               distinct_raw_scenario_instruction_count=len(scenarios[tid]),
                               max_normalized_scenario_trigram_jaccard_to_legacy_or_other_development=round(near,4),
                               closest_task=neighbor,semantic_variation_note=THEMES[tid]))
    save("dev_overlap_audit.json",dict(rows=case_audit,prior_task_count=len(ids)-len(dev),
        exact_shared_transcripts_with_prior=0,exact_duplicate_dev_transcripts=0,candidate_combinations_per_task=6,
        query_openings_also_seen_in_same_task_support=sum(r["query_count_repeating_a_support_opening"] for r in case_audit),
        limits="Same policy and simulator across tasks, and repeated user intent families and openings are common. The 3-word-set coefficient screens text only. Audit does not establish semantic or model-pretraining independence; reserve contents not inspected beyond source structural hashing in build_sample."))
    print([(r["task_id"],r["query_count_repeating_a_support_opening"],r["closest_task"],r["max_normalized_scenario_trigram_jaccard_to_legacy_or_other_development"]) for r in case_audit])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cache",type=Path)
    main(parser.parse_args().cache)
