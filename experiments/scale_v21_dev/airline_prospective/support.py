"""Blind, offline Support projection and exhaustive two-example selection."""
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[1]
V14 = EXP / "scale_v14_dev/goalshift_admission"
V15 = EXP / "scale_v15_dev/goalshift"
CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v14-goalshift-public")
sys.path[:0] = [str(V15), str(V14), str(V14 / "support_check"),
                str(EXP / "scale_v2_dev/source_expansion"), str(EXP / "scale_v1")]
from catalog import digest, visible
from expanded_support import runtime
from project_json import Document
from replay import project
from select_pairs import describe
from term_contrast import receipts

OP_WORDS = {
    "update_reservation_flights": r"flight|rebook|cabin",
    "update_reservation_baggages": r"bag|luggage",
    "update_reservation_passengers": r"passenger|name",
    "cancel_reservation": r"cancel",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def packed(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def read(path):
    return json.loads(path.read_bytes())


def save(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n")


def decode(doc, span):
    return json.loads(doc.raw[span[0]:span[1]])


def public_messages(doc, interval):
    """Only visible speech, non-thinking calls, and their matched public receipts."""
    output = []
    calls = {}
    for span in doc.array(interval):
        fields = doc.fields(span[0])
        role = doc.scalar(fields["role"])
        assert role in {"user", "assistant", "tool"}
        msg = {"role": role}
        if role == "tool":
            cid = doc.scalar(fields["id"])
            name = calls.pop(cid)
            msg.update(id=cid, content="" if name == "think" else doc.scalar(fields["content"]),
                       error=doc.scalar(fields["error"]) if "error" in fields else None)
        else:
            # Prefer the displayed string; missing or empty display falls back to native outward content.
            spoken = doc.scalar(fields["display_content"]) if "display_content" in fields else None
            if not spoken and "content" in fields:
                spoken = doc.scalar(fields["content"])
            msg["content"] = spoken
            items = fields.get("tool_calls")
            if items and doc.raw[items[0]] == 91:
                msg["tool_calls"] = []
                for cspan in doc.array(items):
                    cf = doc.fields(cspan[0])
                    cid, name = (doc.scalar(cf[k]) for k in ("id", "name"))
                    assert cid not in calls
                    calls[cid] = name
                    msg["tool_calls"].append(dict(id=cid, name=name,
                                                  arguments={} if name == "think" else decode(doc, cf["arguments"])))
        output.append(msg)
    assert not calls
    return output


def projection(events, slot):
    encoded = []
    for i, e in enumerate(events, 1):
        role = e[0]
        if role == "call":
            role, text = "assistant", packed(dict(tool=e[1], arguments=e[2]))
        elif role == "tool":
            text = packed(dict(tool=e[1], result=e[2], error=e[3]))
        else:
            text = e[1]
        encoded.append([f"e{i:03}", role, text])
    return {"id": slot, "events": encoded}


def result_object(event):
    if event[0] != "tool" or event[3]:
        return {}
    try:
        obj = json.loads(event[2])
    except (TypeError, ValueError):
        return {}
    return obj if isinstance(obj, dict) else {}


def certificate_features(events, status, material):
    """Only exact-identity, real matched native receipts can supply semantic witnesses."""
    observed = defaultdict(list)
    def add(key, event_ids):
        observed[key].append(tuple(f"e{x:03}" for x in event_ids))
    for r in status:
        key = (r["op"], r["scope"])
        add((*key, "status", r["kind"]), [r["prior_e"], r["call_e"], r["receipt_e"]])
        if r["kind"] not in ("accepted", "rejected"):
            continue
        ci = r["call_e"]
        args = events[ci-1][2]
        reservation = args["reservation_id"]
        prior = r["prior_e"]
        if events[prior-1][1] == "get_reservation_details":
            add((*key, "context", "prewrite_exact_read"), [prior, ci, r["receipt_e"]])
        if r["kind"] != "accepted":
            continue
        # A proposal marker is deliberately a strict text witness, never a verdict about valid assent.
        spoken = [(j, ev) for j, ev in enumerate(events[:ci-1], 1)
                  if ev[0] in ("assistant", "user")]
        if len(spoken) < 2:
            continue
        (j, proposal), (k, reply) = spoken[-2:]
        if (proposal[0] == "assistant" and reply[0] == "user"
            and reservation.lower() in proposal[1].lower()
            and re.search(OP_WORDS[r["op"]], proposal[1], re.I)
            and re.search(r"\b(confirm|proceed|authorize)\b|\?", proposal[1], re.I)
            and re.search(r"^\s*(yes|confirmed|i confirm|please proceed|go ahead)\b", reply[1], re.I)):
            add((*key, "context", "acted_object_proposal"), [j, k, ci, r["receipt_e"]])
    for r in material:
        i, j = r["call_event"], r["receipt_event"]
        args, res = events[i-1][2], result_object(events[j-1])
        rid = res.get("reservation_id")
        if not rid:
            continue
        scope = digest(rid)
        if r["operation"] == "book_reservation":
            # Shared traveler identity alone does not identify a new itinerary.
            if not all(args.get(k) and args.get(k) == res.get(k) for k in ("user_id", "origin", "destination", "flight_type")):
                continue
            scope = digest([rid] + [res[k] for k in ("user_id", "origin", "destination", "flight_type")])
        for field, value in r["verified_terms"].items():
            add((r["operation"], scope, "term:" + field, value), [i, j])
    return observed


def correspond(left, right):
    out = {}
    for (op, obj, channel, x), visits in left.items():
        for (op2, obj2, channel2, y), targets in right.items():
            if (op, obj, channel) != (op2, obj2, channel2) or x == y:
                continue
            if channel == "status" and {x, y} not in ({"accepted", "rejected"}, {"charge", "refund"}):
                continue
            sub = "/".join(sorted([x, y])) if channel == "status" else channel
            k = (op, obj, channel, sub)
            out.setdefault(k, dict(operation=op, scope_sha256=obj, feature=channel, subcategory=sub,
                                   left=list(visits[0]), right=list(targets[0]), left_value=x, right_value=y))
    return out


def coverage_features(events, old_view):
    features = {"v1:" + f for f in describe({"events": old_view})[0]}
    for e in events:
        if e[0] == "call":
            if isinstance(e[2], dict):
                features.update("arg:" + e[1] + ":" + k for k in e[2])
        elif e[0] == "tool":
            res = result_object(e)
            status = "explicit_error" if e[3] or (isinstance(e[2], str) and e[2].startswith("Error:")) else "returned"
            features.add(f"receipt:{e[1]}:{status}")
            features.update("result:" + e[1] + ":" + k for k in res)
    return features


def select(task, by_role, seed):
    v = sorted(by_role)
    alone = set().union(*(set(correspond(by_role[k]["certs"], by_role[k]["certs"])) for k in v))
    pairs = []
    for a, b in combinations(v, 2):
        ra, rb = by_role[a], by_role[b]
        assert ra["model"] != rb["model"]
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


def main():
    start = time.monotonic_ns()
    for name, expected in read(HERE/"registration.lock.json").items():
        assert sha((EXP/name).read_bytes()) == expected
    reg = read(HERE/"roster.json")
    rosters={r["task"]:r for r in reg["selected"]}
    positions=defaultdict(dict)
    for t,r in rosters.items():
        for i,s in enumerate(r["model_heldout_pool"],1):
            assert s["position"] not in positions[s["file"]]
            positions[s["file"]][s["position"]]=(t,f"S{i}",s)
    pins={r["path"]:r["sha256"] for r in read(V14/"source_manifest.json")["files"]}
    failures=defaultdict(list)
    supports={t:{} for t in rosters}
    policies, working, audit = {}, defaultdict(dict), defaultdict(dict)
    sources, runtimes = {}, {}
    for filename, selected in positions.items():
        try:
            raw=(CACHE/filename).read_bytes()
            assert sha(raw) == pins[filename]
            doc=Document(raw); root=doc.fields(); info=doc.fields(root["info"][0])
            env=doc.fields(info["environment_info"][0])
            policy=doc.scalar(env["policy"])
            agent=doc.scalar(doc.fields(info["agent_info"][0])["llm"])
            user=doc.scalar(doc.fields(info["user_info"][0])["llm"])
            commit=doc.scalar(info["git_commit"])
            runtimes[commit]=runtime(CACHE,commit)
            assert all(runtimes[commit].values())
            sources[filename]={"bytes":len(raw),"sha256":pins[filename],"agent":agent,"runtime":commit}
            need={t for t,role,s in selected.values()}
            initial={}
            for span in doc.array(root["tasks"]):
                fields=doc.fields(span[0]); tid=doc.scalar(fields["id"])
                if tid in need:
                    # Fingerprint original value spans; no scenario/hidden objective is decoded.
                    a,b=fields["initial_state"];initial[tid]=sha(raw[a:b])
            for pos,span in enumerate(doc.array(root["simulations"])):
                if pos not in selected:
                    continue
                t,slot,s=selected[pos]
                try:
                    assert (s["agent"],s["user_model"],s["runtime_git_commit"])==(agent,user,commit)
                    assert digest(policy)==s["policy_sha256"]==rosters[t]["policy_sha256"]
                    row=doc.fields(span[0]); assert doc.scalar(row["id"])==s["record_id"] and doc.scalar(row["task_id"])==t
                    assert doc.scalar(row["trial"])==s["trial"] and doc.scalar(row["seed"])==s["declared_seed"]
                    messages=public_messages(doc,row["messages"])
                    events,errors=visible(messages)
                    assert not errors and digest(events)==s["visible_sha256"] and len(events)==s["events"]
                    view,state,_=project(doc,span,s,t)
                    terms=receipts(messages)
                    certs=certificate_features(events,state,terms)
                    supports[t][slot]=projection(events,slot)
                    working[t][slot]=dict(certs=certs,features=coverage_features(events,view),model=agent)
                    assert policies.setdefault(t,policy)==policy
                    audit[t][slot]=dict(archive=filename,archive_sha256=pins[filename],position=pos,
                                        record_id=s["record_id"],model=agent,user_model=user,
                                        registered_scene_sha256=s["scene_sha256"],initial_state_byte_sha256=initial[t],
                                        runtime_commit=commit,policy_sha256=digest(policy),declared_seed=s["declared_seed"],
                                        visible_sha256=digest(events),projection_sha256=sha(packed(supports[t][slot]).encode()),
                                        event_count=len(events),term_receipts=len(terms),state_certificates=len(state))
                except (AssertionError,ValueError,KeyError,TypeError) as err:
                    failures[t].append({"role":slot,"failure":type(err).__name__,"detail":str(err)})
        except (AssertionError,OSError,KeyError,ValueError) as err:
            for t,slot,_ in selected.values():
                failures[t].append({"role":slot,"failure":type(err).__name__,"detail":str(err)})
    sort_start=time.monotonic_ns()
    choices, runtime_cost={},{}
    for t in rosters:
        now=time.perf_counter_ns()
        if set(working[t])!={"S1","S2","S3"} or set(audit[t])!=set(working[t]):
            failures[t].append({"failure":"incomplete registered support pool"})
        if not failures[t]:
            same_state = all(len({s[k] for s in audit[t].values()})==1
                             for k in ("initial_state_byte_sha256","registered_scene_sha256","policy_sha256"))
            same_rt=len({digest(runtimes[s["runtime_commit"]]) for s in audit[t].values()})==1
            same_models=len({s["model"] for s in audit[t].values()})==3
            distinct_runs=all(len({s[k] for s in audit[t].values()})==3 for k in ("record_id","visible_sha256","user_model"))
            if not (same_state and same_rt and same_models and distinct_runs):
                failures[t].append({"failure":"identity or runtime objects do not meet registered conditions"})
        choices[t]=(dict(random=[], coverage=[], evidence=[], missing_reason=failures[t]) if failures[t]
                    else select(t,working[t],reg["seed"]))
        runtime_cost[t]=time.perf_counter_ns()-now
    save("supports.json",supports);save("policies.json",policies)
    save("selection.json",{"tasks":choices,"algorithm":"Maximum native/v1 feature union, then symmetric feature difference, then lexical role order. Evidence maximizes distinct same-object status/applied term contrasts absent from every singleton, then complementary exact read/acted proposal also absent from every singleton. Strict gain required. Min SHA256 of canonical [registered seed, task, role pair] selects random."})
    save("selection_costs.json",dict(sources=sources,runtime_objects=runtimes,roles=audit,missing=dict(failures),
         tasks=len(rosters),eligible=sum(bool(v["coverage"]) for v in choices.values()),
         pairs=sum(len(v.get("options",[])) for v in choices.values()),changed=sum(v.get("changed",False) for v in choices.values()),
         source_file_bytes=sum(s["bytes"] for s in sources.values()),projection_bytes=(HERE/"supports.json").stat().st_size,
         selection_ns_by_task=runtime_cost,load_and_projection_ms=(sort_start-start)/1e6,
         total_ms=(time.monotonic_ns()-start)/1e6,query_episodes_decoded=0,model_calls=0,
         scope="Declared initial state spans, registered persona-inclusive scenario hash, pinned archived policy, public Git objects and visible native call links. Restored live backend state cannot be independently observed; witnesses describe differences, not compliance."))
    for name in ("supports.json","selection.json","selection_costs.json","policies.json"):
        print(name,sha((HERE/name).read_bytes()))
    print("choices",[(t,v.get("changed"),len(v.get("options",[]))) for t,v in choices.items()])


if __name__ == "__main__":
    main()
