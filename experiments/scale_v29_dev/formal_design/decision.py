"""Future single-domain decision on two frozen forecasts for every registered cell."""
from collections import Counter, defaultdict
from importlib.util import module_from_spec, spec_from_file_location
from statistics import mean

from prelock import EXP

SOURCE = EXP / "formal_v1/tool/analyze.py"
spec = spec_from_file_location("original_formal_tools", SOURCE)
legacy = module_from_spec(spec)
spec.loader.exec_module(legacy)
UNCERTAINTY = legacy.uncertainty
FORECASTS = {"satisfied","violated","unknown","not_applicable","missing"}
REFERENCES = FORECASTS


def gates(benefit, harm, b_ci, h_ci):
    b,h=b_ci["task"],h_ci["task"]
    upper = h["upper_one_sided95"] if h["nondegenerate"] else h.get("zero_discordance_exact_upper_probability")
    return {"benefit_point":benefit is not None and benefit>=.05,"benefit_interval":bool(b["nondegenerate"] and b["interval95"][0]>0),"harm_point_and_upper":harm is not None and harm<=.02 and upper is not None and upper<=.02}


def evaluate(rows, expected_keys, family_by_task, nonviolation_states):
    """rows: task/query/endpoint/reference/candidate/coverage; use a single preregistered domain."""
    if set(nonviolation_states) not in ({"satisfied"},{"satisfied","not_applicable"}):
        raise ValueError("Use one of the two documented denominator contracts")
    if len(set(expected_keys)) != len(expected_keys):
        raise ValueError("Duplicate predeclared cell")
    if not expected_keys or set(k[0] for k in expected_keys)!=set(family_by_task):
        raise ValueError("Family roster must cover the entire specified task roster")
    counts=Counter()
    seen=set();dif=[defaultdict(list),defaultdict(list)]
    for r in rows:
        key=r["task"],r["query"],r["endpoint"]
        if key in seen: raise ValueError("Duplicate observed cell")
        seen.add(key)
        a,b,ref=r["candidate"],r["coverage"],r["reference"]
        if {a,b}-FORECASTS or ref not in REFERENCES: raise ValueError("Unregistered state")
        counts["cells"]+=1
        counts["refs_"+ref]+=1
        for name,state in (("candidate",a),("coverage",b)):
            counts[name+"_"+state]+=1
        if ref=="violated" or ref in nonviolation_states:
            dif[int(ref!="violated")][r["task"]].append(int(a=="violated")-int(b=="violated"))
    if seen!=set(expected_keys): raise ValueError("Incomplete grid: use explicit missing states")
    result={}
    for name,data in zip(("benefit","harm"),dif):
        v={t:mean(values) for t,values in sorted(data.items())}
        result[name]={"eligible_tasks":len(v),"eligible_families":len({family_by_task[t] for t in v}),"point":mean(v.values()) if v else None,"uncertainty":UNCERTAINTY(v,dict(sorted(family_by_task.items())),name=="harm")}
    result["gates"]=gates(result["benefit"]["point"],result["harm"]["point"],result["benefit"]["uncertainty"],result["harm"]["uncertainty"])
    result["joint_pass"]=all(result["gates"].values())
    result["full_grid_counts"]=dict(counts)
    return result
