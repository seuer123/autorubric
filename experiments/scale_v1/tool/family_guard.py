"""Compute case-family IDs solely from official scenario instructions, avoiding held-out conversations, rewards and action targets."""
import argparse
import collections
import hashlib
import json
import re
from pathlib import Path

from build_sample import BASE, load, normalized_prompt, save, sha

# Symmetric rules for all stages, frozen before scanning any reserved task instruction content.
# A component connects lexical near-duplicates or exact coarse intent combinations within one domain.
RULES={
"airline": {
    "cancel":r"\bcancel(?:lation|lations|led|ing)?\b",
    "change_class":r"\b(?:cabins?|upgrade|downgrade|upgrading|downgrading)\b",
    "reschedule":r"\b(?:reschedul\w*|change|modify|switch)\b.{0,45}\b(?:dates?|flight[s]?|itinerar\w+)\b",
    "reserve":r"\b(?:book|reserve|purchase)\b.{0,45}\b(?:flight|ticket|trip|seat|reservation)\w*\b",
    "compensation":r"\b(?:compensation|compensate|certificate|voucher)\b",
    "baggage":r"\b(?:baggage|bags?|luggage)\b",
},
"retail":{
    "exchange":r"\b(?:exchange|exchanging|swap|replace|replacement)\b",
    "return":r"\b(?:returns?|returning|send back)\b",
    "cancel":r"\bcancel(?:ling|ing|lation|led)?\b",
    "address":r"\baddress\b",
    "modify":r"\b(?:modify|modification|change|switch)\b.{0,45}\b(?:item|product|order|option|color|size)\w*\b",
    "charge":r"\b(?:most recent|last order|how much|total cost|total price)\b",
}}
THRESHOLD=.35


def metadata_signatures(cache, allowed):
    texts=collections.defaultdict(set)
    for src in load(BASE/"source_manifest.json"):
        name=Path(src["path"]).name
        raw=(cache/name).read_bytes()
        assert sha(raw)==src["sha256"]
        domain=name.rsplit("-",1)[1].removesuffix(".json")
        for r in json.loads(raw):
            task=f"tau-{domain}-{r['task_id']}"
            if task in allowed:
                texts[task].add(normalized_prompt(r["info"]["task"]["instruction"]))
    return texts


def main(cache):
    dev=set(load(BASE/"development.json"))
    prior=set(load(BASE/"inventory.json")["prior_exclusions"])
    reserve=set(load(BASE/"reserve_ids.json"))
    known=prior|dev
    allowed=known|reserve
    texts=metadata_signatures(cache,allowed)
    assert set(texts)==allowed
    descriptions={}
    for task,scenarios in texts.items():
        domain=task.split("-")[1]
        signature=tuple(sorted(k for k,pat in RULES[domain].items() if any(re.search(pat,s) for s in scenarios)))
        grams=set()
        for s in scenarios:
            words=s.split()
            grams.update(zip(words,words[1:],words[2:]))
        descriptions[task]=(domain,signature,grams)
    parents={t:t for t in allowed}
    def find(t):
        if parents[t]!=t:
            parents[t]=find(parents[t])
        return parents[t]
    edges=[]
    tasks=sorted(allowed)
    for n,a in enumerate(tasks):
        da,sa,ga=descriptions[a]
        for b in tasks[n+1:]:
            db,sb,gb=descriptions[b]
            if db!=da:continue
            similarity=len(ga&gb)/max(1,len(ga|gb))
            if (sa and sa==sb) or similarity>=THRESHOLD:
                ra,rb=find(a),find(b)
                parents[max(ra,rb)]=min(ra,rb)
                edges.append((a,b))
    clusters=collections.defaultdict(list)
    for t in tasks:clusters[find(t)].append(t)
    registry=[];safe=[];within=[];unresolved=[]
    for members in sorted(clusters.values()):
        # Stable component ID independent of union ordering.
        fam="F-"+sha(sorted(members))[:12]
        anchored=bool(set(members)&known)
        unclear=any(not descriptions[t][1] for t in members)
        classification="known_family" if anchored else ("unclassified" if unclear else "family_holdout_candidate")
        for t in members:
            split="prior" if t in prior else "development" if t in dev else "reserve"
            registry.append(dict(task_id=t,split=split,family_id=fam,group_status=classification))
            if t in reserve:
                (within if anchored else unresolved if unclear else safe).append(t)
    result=dict(rule_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),stable_family_count=len(clusters),
        release="Mechanical text-metadata protection, no published support/query logs, simulated outcomes, expected actions or method scores of reserved tasks were examined. Coarse rule families do not certify semantic novelty.",
        constraint="Reserve all members of a component together. Use family_holdout_candidate components for a cross-family test; report known_family only as held-out task IDs within seen family. Unclassified reserve components require separate blind scenario-metadata review. If subsequent development uses any member of a reserve component, mark the full component as seen before any confirmatory score.",
        tasks=registry,counts={"reserve":len(reserve),"known_family":len(within),"unclassified":len(unresolved),"family_holdout_candidate":len(safe),
            "family_holdout_candidate_components":len({r["family_id"] for r in registry if r["group_status"]=="family_holdout_candidate" and r["split"]=="reserve"})})
    assert set(safe)|set(within)|set(unresolved)==reserve
    save("family_registry.json",result)
    print(result["counts"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("cache",type=Path)
    main(parser.parse_args().cache)
