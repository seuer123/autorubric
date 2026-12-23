"""Planning sensitivity for the one-sided false-penalty gate, from public metadata only."""

from pathlib import Path
from math import ceil, log, log1p
import json

from extra_sources import BASE, HERE
from fetch import save, sha

ALPHA = 0.05
MARGIN = 0.02


def upper_zero_events(n):
    return 1 - ALPHA ** (1 / n)


def main():
    catalog_path = BASE / "catalog.json"
    shortlist_path = BASE / "shortlist.json"
    catalog = json.loads(catalog_path.read_bytes())
    shortlist = json.loads(shortlist_path.read_bytes())
    reserved = set(shortlist["reserve_no_reference_review"])
    development = {r["task"] for r in shortlist["tasks"]}
    assert not reserved & development
    families = {r["task"]: r["goal_sequence_sha256"] for r in catalog["eligible_structural_candidates"] if r["domain"] == "airline"}
    assert reserved | development == set(families)
    reserve_families = {families[t] for t in reserved}
    developed_families = {families[t] for t in development}
    exact_floor = ceil(log(ALPHA) / log1p(-MARGIN))
    assert upper_zero_events(exact_floor) <= MARGIN < upper_zero_events(exact_floor - 1)
    representative_sizes = sorted({len(reserve_families), len(reserved), 90, exact_floor})
    result = {"catalog_sha256": sha(catalog_path.read_bytes()), "shortlist_sha256": sha(shortlist_path.read_bytes()),
              "reserve_tasks": len(reserved), "reserve_goal_sequence_proxy_groups": len(reserve_families),
              "proxy_groups_with_no_open_development_task": len(reserve_families - developed_families),
              "margin": MARGIN, "one_sided_confidence": 1 - ALPHA, "exact_n_floor_in_zero_events_case": exact_floor,
              "zero_events_upper_by_hypothetical_independent_negative_n": {str(n): upper_zero_events(n) for n in representative_sizes},
              "scope": "Conservative zero-discordance check for an independent Bernoulli event indicator flagging any new false penalty per negative-eligible unit. It applies only in that regime and does not estimate formal power, observation variance, or the endpoint-level paired mean generally. The metadata grouping proxies are not established independent clusters. Improvement that also reduces false penalties can support paired estimation differently."}
    save(HERE / "sample_floor.json", result)
    print(result)


if __name__ == "__main__":
    main()
