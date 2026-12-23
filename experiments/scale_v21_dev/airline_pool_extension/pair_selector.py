"""Registered v21 selector with same-model pairs omitted."""
from itertools import combinations
from support import correspond, digest


def select(task, by_role, seed):
    v = sorted(by_role)
    alone = set().union(*(set(correspond(by_role[k]["certs"], by_role[k]["certs"])) for k in v))
    pairs = []
    for a, b in combinations(v, 2):
        ra, rb = by_role[a], by_role[b]
        if ra["model"] == rb["model"]:
            continue
        f, g = ra["features"], rb["features"]
        observed = correspond(ra["certs"], rb["certs"])
        exclusive = {k: obs for k, obs in observed.items() if k not in alone}
        ranks = [sum(k[2] in ("status",) or k[2].startswith("term:") for k in exclusive),
                 sum(k[2] == "context" for k in exclusive)]
        pairs.append(dict(pair=[a,b], coverage_rank=[len(f|g),len(f^g)], evidence_rank=ranks,
                          pair_only_witnesses=list(exclusive.values()), within_singleton_also_count=len(observed)-len(exclusive)))
    base = max(pairs, key=lambda p: p["coverage_rank"])
    best = max(pairs, key=lambda p: (p["evidence_rank"],p["coverage_rank"]))
    winner = best if best["evidence_rank"] > base["evidence_rank"] else base
    h = lambda p: digest([seed,task,p["pair"]])
    random = min(pairs,key=h)
    return dict(random=random["pair"],coverage=base["pair"],evidence=winner["pair"],
                changed=winner["pair"] != base["pair"], evidence_strict_gain=winner["evidence_rank"] > base["evidence_rank"],
                evidence_fallback_to_coverage=winner is base, options=pairs)
