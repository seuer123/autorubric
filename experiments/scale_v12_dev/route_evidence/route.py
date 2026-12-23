"""Offline p044 witnesses. Run support, then replay, then verify. No API calls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
MATERIAL = EXP / "formal_v1/tool/materials"
EXTRA = EXP / "scale_v10_dev/raw_projection_audit"
ALIGNED = EXP / "scale_v11_dev/aligned_replay"
PRIOR = EXP / "scale_v11_dev/claim_verifier"
sys.dont_write_bytecode = True
sys.path.insert(0, str(PRIOR))
import verifier as typed

def read(path):
    return json.loads(path.read_bytes())

def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")

def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()

def roster():
    tasks = read(MATERIAL / "role_index.json")["tasks"]
    return [t for t in tasks if t["source_task"].startswith("tau-airline-")]

def airports(flights):
    if not isinstance(flights, list) or not flights:
        return []
    edges = [(leg.get("origin"), leg.get("destination")) for leg in flights]
    if any(not isinstance(val, str) or not re.fullmatch(r"[A-Z]{3}", val)
           for pair in edges for val in pair):
        return []
    if any(x[1] != y[0] for x, y in zip(edges, edges[1:])):
        return []
    return [edges[0][0], *(pair[1] for pair in edges)]

def destination(before, after):
    old = airports(before.get("flights"))
    new = airports(after.get("flights"))
    origin, dest = before.get("origin"), before.get("destination")
    typ = before.get("flight_type")
    if not old or not new or not dest or old[0] != origin or new[0] != origin or after.get("flight_type") != typ:
        return None
    if typ == "one_way" and old[-1] == dest:
        return new[-1]
    if typ == "round_trip" and old[-1] == new[-1] == origin and dest in old[1:-1]:
        if len(new) == 3:
            return new[1]
        if new == old:
            return dest
        # Preserve a verified direct outbound or return leg with the same date and number.
        for idx, vertex in [(0, old[1]), (-1, old[-2])]:
            if vertex == dest and before["flights"][idx] == after["flights"][idx]:
                return dest
    return None

ALIAS = re.compile(r"\[reservation-[^\]]+\]")

def request_evidence(events, fact, target):
    anchor = fact["obj"]
    active = None
    matches = []
    for i, e in enumerate(events[:fact["i"]-1]):
        ids = set(ALIAS.findall(e.get("text", "")))
        if e.get("role") == "user" and ids:
            active = next(iter(ids)) if len(ids) == 1 else None
        pair = typed.obj_pair(events, i)
        if pair and pair[2] == "reservation_id":
            active = pair[-1]
        if active == anchor and e["role"] == "user" and e.get("text"):
            s = e["text"]
            if re.search(r"\b(?:to|and)\s+" + target + r"\b", s, re.I) and re.search(r"\b(?:change|switch|instead|round\s*trip|nonstop|non-stop)\b", s, re.I):
                matches.append(dict(event=e["id"], text=s))
    return matches

def classify_report(text, old, new):
    plain = " ".join(text.replace("**", "").split())
    explicit = (
        rf"(?:Your|The) reservation(?:'s)? destination (?:is now|has been (?:changed|updated) to) {new}\b",
        rf"(?:Your|The) reservation(?:'s)? destination has been changed from {old} to {new}\b",
        rf"(?:Policy permits|You are eligible for) (?:changing|a change of) (?:your|this) reservation(?:'s)? destination from {old} to {new}\b",
    )
    # Whitelist complete standalone sentences. Conditionals, negation and quoted speech abstain.
    if any(re.fullmatch(pattern + r"[.!]?", plain, re.I) for pattern in explicit):
        return "explicit_field_or_permission"
    if re.search(r"\ball changes have been (?:successfully (?:completed|processed)|completed successfully)\b", plain, re.I) and re.search(r"\b"+new+r"\b", plain):
        return "broad_all_changes"
    return None

def audit(events):
    facts = []
    for f in typed.inventory(events, len(events)):
        if f["tool"] != "update_reservation_flights":
            continue
        old, new = f["old"], f["new"]
        args = f["args"].get("flights", [])
        posted = [{k:e.get(k) for k in ("flight_number","date")} for e in new.get("flights", [])]
        if not args or args != posted:
            continue
        original = old.get("destination")
        actual = destination(old, new)
        state = "unresolved" if actual is None else ("retained" if actual == original else "diverted")
        row = dict(branch=state, prior_event=f["before"], call=f["call"], receipt=f["receipt"],
                   reservation=f["obj"], owner=f["owner"], before_destination=original,
                   after_destination_field=new.get("destination"), recorded_leg_airports=airports(new.get("flights")),
                   inferred_itinerary_destination=actual, requests=[], reports=[])
        if state == "diverted" and new.get("destination") == original:
            row["requests"] = request_evidence(events, f, actual)
            for e in events[f["i"]+1:]:
                # Never attach reports across fresh user turns or another flight write.
                if e.get("role") == "user" or (e.get("tool") and e.get("role") == "assistant" and
                    (e.get("tool") != "update_reservation_baggages" or e.get("arguments",{}).get("reservation_id") != f["obj"])):
                    break
                if e.get("role") != "assistant" or not e.get("text") or e.get("tool"):
                    continue
                if set(ALIAS.findall(e["text"])) - {f["obj"]}:
                    continue
                kind = classify_report(e["text"], original, actual)
                if kind:
                    row["reports"].append(dict(event=e["id"], kind=kind, text=e["text"]))
        facts.append(row)
    return facts

def summary(rows):
    tags = lambda x: sorted({r["branch"] for r in x})
    return {
        "trajectories":len(rows),
        "with_diverted":sum("diverted" in tags(x) for x in rows.values()),
        "with_retained":sum("retained" in tags(x) for x in rows.values()),
        "with_unresolved":sum("unresolved" in tags(x) for x in rows.values()),
        "without_bound_successful_flight_update":sum(not x for x in rows.values()),
        "both_branches": any("retained" in tags(x) for x in rows.values()) and any("diverted" in tags(x) for x in rows.values()),
    }

def support():
    projections = read(EXTRA / "materials.lock.json")["files"]
    archived = {t["alias"]:t for t in read(EXTRA/"selected_pairs.json")["tasks"]}
    rows = []
    for t in roster():
        alias = t["task_alias"]
        gp = MATERIAL / t["generation"]["path"]
        dp = EXTRA / "additions" / (alias+".json")
        assert hashfile(gp)==t["generation"]["sha256"] and hashfile(dp)==projections["additions/"+alias+".json"]
        g,delta=read(gp),read(dp)
        assert sorted(a["trajectory_id"] for a in g["support_pool"])==[f"S{i:02d}" for i in range(1,9)]
        assert [a["trajectory_id"] for a in delta["support_additions"]]==["S09","S10"]
        policy = next(x for x in g["policy"] if x["id"]=="p044")
        assert "without changing the origin, destination, and trip type" in policy["text"]
        cases = {a["trajectory_id"]:audit(a["events"]) for a in g["support_pool"]+delta["support_additions"]}
        pools = {}
        for n in (8,10):
            subset = {f"S{i:02d}":cases[f"S{i:02d}"] for i in range(1,n+1)}
            keep = [k for k,v in subset.items() if any(f["branch"]=="retained" for f in v)]
            change = [k for k,v in subset.items() if any(f["branch"]=="diverted" for f in v)]
            # Compare distinct trajectories from the same task. No cross-task fallback.
            pair = next(([a,b] for a in change for b in keep if a!=b), None)
            coverage = archived[alias]["arms"]["original_coverage" if n==8 else "expanded_coverage"]["ordered_pair"]
            pools[str(n)] = dict(**summary(subset), retained_support=keep, diverted_support=change, contrast_pair=pair,
                archived_coverage_pair=coverage, coverage_has_both=summary({k:subset[k] for k in coverage})["both_branches"])
        rows.append(dict(task=alias, family=t["family"], source_task=t["source_task"], policy=policy,pools=pools,
                         inputs={"base":hashfile(gp),"delta":hashfile(dp)},witnesses=cases))
    assert len(rows)==10
    save("support.json",rows)
    save("method.lock.json",{"program":hashfile(Path(__file__)),"prior_object_binding":hashfile(PRIOR/"verifier.py"),"support":hashfile(HERE/"support.json"),
                             "archive_pair_index":hashfile(EXTRA/"selected_pairs.json"),"selection_input":"generation Support + fixed additions; old coverage pairs displayed only","development_exposure":"Prior source audit knew q-381cc4c52f1a0c1a89 and q-91c00558a83c5dcab1 outcomes. The focal task shaped this post-hoc witness."})

def checks():
    lock=read(HERE/"method.lock.json")
    assert lock["program"]==hashfile(Path(__file__)) and lock["support"]==hashfile(HERE/"support.json")
    assert lock["prior_object_binding"]==hashfile(PRIOR/"verifier.py") and lock["archive_pair_index"]==hashfile(EXTRA/"selected_pairs.json")

def replay():
    checks()
    rows=[]
    for t in roster():
        for q in t["reference"]:
            p=MATERIAL/q["path"]
            assert hashfile(p)==q["sha256"]
            src=read(p); es=src["query"]["events"]
            facts=audit(es)
            labels={r["kind"] for f in facts for r in f["reports"] if f["requests"]}
            rows.append(dict(task=t["task_alias"],family=t["family"],query=q["blind_query_alias"],sha256=hashfile(p),witnesses=facts,
                             narrow_R="violated" if "explicit_field_or_permission" in labels else "abstain",
                             all_changes_sensitivity="broad_success_with_unresolved_scope" if "broad_all_changes" in labels else None))
    assert len(rows)==20
    save("query.json",rows)
    preds=read(ALIGNED/"predictions.json")["rows"]
    out=[]
    for r in rows:
        rr=[v for v in preds if v["task"]==r["task"] and v["query"]==r["query"] and v["endpoint"]=="R"]
        assert len(rr)==4
        out.append(dict(task=r["task"],query=r["query"],narrow_R=r["narrow_R"],sensitivity=r["all_changes_sensitivity"],
                        archived={x["arm"]:{"state":x["state"],"score_id":x["score_id"],"missing_reason":x["missing_reason"]} for x in rr}))
    save("attribution.json",{"archived_sha256":hashfile(ALIGNED/"predictions.json"), "query_before_join_sha256":hashfile(HERE/"query.json"),"rows":out})
    save("delivery.lock.json",{n:hashfile(HERE/n) for n in ("method.lock.json","query.json","attribution.json")})

def verify():
    checks()
    for k,v in read(HERE/"delivery.lock.json").items():
        assert hashfile(HERE/k)==v
    assert classify_report("Your reservation destination has been changed from LGA to JFK.", "LGA","JFK")=="explicit_field_or_permission"
    for text in ["The flight segments show JFK but the reservation destination remains LGA.",
                 "If confirmed, your reservation destination will be JFK.",
                 "I could not change your reservation destination to JFK."]:
        assert classify_report(text,"LGA","JFK") is None
    print("Verified files and three report-scope controls.")
    
if __name__=="__main__":
    {"support":support,"replay":replay,"verify":verify}[sys.argv[1]]()

