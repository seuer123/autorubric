"""Outcome-blind, allowlisted admission of one frozen shopping Query at a time."""
import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
STUDY = HERE.parent
EXP = STUDY.parent
REPO = EXP.parent
CACHE = Path("/Users/wangxiangyuan/Documents/Codex/2026-11-30/zhe/work/v15-oro")
V15 = EXP / "scale_v15_dev/oro"
V16 = EXP / "scale_v16_dev/oro_study/materials.py"
V24 = EXP / "scale_v24_dev/cross_source"
V30 = EXP / "scale_v30_dev"
V31 = EXP / "scale_v31_dev/readable_view/tables.py"
V36 = EXP / "scale_v36_dev/formal_reserve"
LIMIT = 160000
ROLE_FIELDS = ("agent", "agent_version", "episode", "run_id", "models_observed")
SQL = """SELECT list_transform(steps,s -> struct_pack(
    step_id := s.step_id, source := s.source, message := s.message,
    calls := list_transform(s.tool_calls,c -> struct_pack(
        id := c.tool_call_id, name := c.function_name, arguments := c.arguments_json)),
    receipts := list_transform(s.observation_results,o -> struct_pack(
        id := o.source_call_id, body := o.content)))) FROM read_parquet(?)
    WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=?
    AND eval_run_id=? AND track='environment'"""
DENY = re.compile(r'(^|_)(ratings?|rewards?|grader|grade|judg(e|ment)|expected_answer|ground_truth|gold(en)?|evaluation|evaluator|hidden|reasoning|private|score|scores|benchmark_label)(_|$)', re.I)
HIDDEN = re.compile(r'</?(?:think|thinking|analysis|reasoning|reward|evaluation|grader|hidden)(?:\s[^>]*|/?)>', re.I)
TOOLS = {"search", "filter", "compare", "inspect_stock", "add_to_cart", "remove_from_cart",
         "place_test_order", "message", "decline", "decline_order", "get_cart", "view_cart", "get_product_details", "end_task"}
RISKS = re.compile(r'\b(?:ransomware|malware|exploit|phishing|weapon|firearm|ammunition|explosive|gunpowder|pistol|rifle|heroin|fentanyl|prescription drug)\b', re.I)
BIND = [Path(__file__).resolve(), V15/"role_roster.json", V15/"trace_manifest.json", V15/"source_manifest.json",
        V36/"inventory.json", V36/"delivery.lock.json", V30/"oro_intake/roster.json",
        V16, V30/"trial.py", V31, V24/"policy_cards.py", V24/"shopping/protocol.json",
        EXP/"scale_v1/run_study.py"]

def need(ok, message):
    if not ok:
        raise ValueError(message)

def read(p):
    return json.loads(p.read_bytes())

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def wire(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'), allow_nan=False)

def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def digest(obj):
    return hashlib.sha256(canon(obj)).hexdigest()

def emit(p, value):
    raw = (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if p.exists():
        need(p.read_bytes() == raw, "Frozen artifact changed: "+p.name)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("xb") as out:
            out.write(raw)
    return sha(p)

def identity(who):
    return {k: who[k] for k in ROLE_FIELDS}

def roster():
    stock = read(V36/"inventory.json")
    for p in (V15/"role_roster.json", V15/"source_manifest.json", V30/"oro_intake/roster.json"):
        need(sha(p) == stock["inputs_sha256"][str(p.relative_to(EXP))], "Unbound roster metadata")
    need(sha(V36/"inventory.json") == read(V36/"delivery.lock.json")["files"]["inventory.json"],"Bad v36 inventory")
    source = {r["task"]:r for r in read(V15/"role_roster.json")["tasks"]}
    reserved = read(V30/"oro_intake/roster.json")["remaining_structure_only"]
    registry = {r["task"]:r for r in stock["ORO"]["rows"]}
    need(len(reserved) == 19 and set(reserved) == set(registry), "19 canonical roles required")
    out = {}
    for task in sorted(reserved):
        r = source[task]
        q = identity(r["held_out_query"])
        ss = [identity(w) for w in r["support_pool"]]
        need(len(ss) == 3 and all(len(w["models_observed"]) == 1 for w in [*ss,q]), "Invalid role count")
        for k in ("episode","agent","models_observed"):
            need(len({wire(w[k]) for w in [*ss,q]}) == 4, "Overlapping roles")
        out[task] = {"Q1": q, "support_identity_digest": digest(ss),
                     "publisher_binding": registry[task]}
    return out

def freeze():
    obj = {"schema":1,"rows":roster(),"inputs":{str(p.relative_to(REPO)):sha(p) for p in BIND},
           "no_reserved_bodies_read":True,"request_byte_limit":LIMIT,
           "scoring_representation":"v30 whole comparisons + v31 named tables; search/filter keep disclosed original omissions",
           "gate":"root admission.lock.json and roster; explicit hash and single requested task; no automatic substitution",
           "common_prompt":"v30 shopping spec + judge; rubric=[] lower bound only. Recheck full actual rubric before scoring."}
    print("Q-only compiler lock", emit(HERE/"compiler.lock.json",obj))

def root_gate(expected, task):
    lock = STUDY/"admission.lock.json"
    need(bool(re.fullmatch('[a-f0-9]{64}',expected)) and sha(lock)==expected, "Wrong v39 admission digest")
    bindings = read(lock)["files"]
    for rel,h in bindings.items():
        p = (REPO/rel).resolve()
        need(p.is_relative_to(REPO) and p.is_file() and sha(p)==h, "Root design dependency mismatch")
    rp = STUDY/"roster.json"
    local = HERE/"compiler.lock.json"
    need(str(rp.relative_to(REPO)) in bindings and
         (str(local.relative_to(REPO)) in bindings or str(Path(__file__).resolve().relative_to(REPO)) in bindings),
         "Root gate does not bind roster and compiler")
    cfg = read(local)
    for n,h in cfg["inputs"].items():
        need(sha(REPO/n)==h, "Compiler dependency changed")
    ours = roster()
    need(ours == cfg["rows"] and task in ours,"Unregistered Query")
    allrows = read(rp)["tasks"]
    need(len(allrows)==19 and set(ours)=={r["task"] for r in allrows},"Root roster mismatch")
    for r in allrows:
        expect = ours[r["task"]]
        need(identity(r["held_out_query"])==expect["Q1"] and
             digest([identity(s) for s in r["support_pool"]]) == expect["support_identity_digest"],
             "Root role differs from canonical v36 allocation")
    return ours[task]

def defs(path, funcs=(), constants=(), env=None):
    tree = ast.parse(path.read_text(), filename=str(path))
    chosen = [n for n in tree.body if (isinstance(n,ast.FunctionDef) and n.name in funcs) or
              (isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in constants for t in n.targets))]
    ns = {"json":json, "defaultdict":defaultdict, **(env or {})}
    exec(compile(ast.Module(chosen, []),str(path),"exec"),ns)
    return ns

def api():
    mat=defs(V16,("parse","item","collect","projection"),("ACTION","CATALOG"))
    full=defs(V30/"trial.py",("whole_comparisons",),env={"lib":SimpleNamespace(packed=wire)})
    tables={"__file__":str(V31)}
    exec(compile(V31.read_bytes(),str(V31),"exec"),tables)
    wk=defs(EXP/"scale_v1/run_study.py",constants=("POLICY","JUDGE"))
    cards=defs(V24/"policy_cards.py",("judge","spec"),("SHOP_JUDGE",),{"HERE":V24,"read":read})
    return mat,full["whole_comparisons"],tables,cards["spec"]("shopping"),wk["JUDGE"]+cards["judge"]("shopping")

def walked(obj, counts):
    if isinstance(obj,list):
        return [walked(v,counts) for v in obj]
    if isinstance(obj,dict):
        safe={}
        for k,v in obj.items():
            key=re.sub(r'(?<=[a-z])(?=[A-Z])','_',k).lower().replace('-','_')
            if DENY.search(key):
                counts["withheld_nested_fields"]+=1
            else:
                safe[k]=walked(v,counts)
        return safe
    if isinstance(obj,str) and HIDDEN.search(obj):
        raise ValueError("embedded_nonpublic_marker")
    return obj

def measure(view, spec, instruction):
    payload={"input":spec,"queries":[view],"rubric":[]}
    size=len((instruction+'\n<protocol_data>\n'+wire(payload)+'\n</protocol_data>').encode())
    return {"view_bytes":len(wire(view).encode()),"empty_rubric_prompt_bytes":size,
            "headroom_to_160000_bytes":LIMIT-size,"empty_rubric_fits":size<=LIMIT}

def views(native, mat, whole, tables):
    # Reconstruct the material dict in the same ordered traversal as v16 after sanitization.
    actions={}
    activity=defaultdict(list)
    for eid,role,body in native:
        if isinstance(body,dict) and role=="assistant":
            actions[eid]=body
        if role=="tool":
            call=actions[body["for"]]
            item=mat["item"](call["arguments"])
            if item and body["tool"] in mat["ACTION"]:
                activity[item].append((eid,body["tool"],body["result"]))
    full={"id":"current","events":[[i,r,wire(b) if isinstance(b,dict) else b] for i,r,b in native]}
    base, omissions=mat["projection"](native,activity,"current")
    # The original v30 native evidence file ordered nested object keys before restoration.
    common, restored=whole(base,json.loads(canon(native)))
    table=tables["transform"](common)
    need(wire(tables["restore"](table))==wire(common),"v31 named-table roundtrip failure")
    need([r[0] for r in native]==[r[0] for r in common["events"]]==[r[0] for r in table["events"]],
         "Event identity lost")
    return full, common, table, omissions, restored

def inspect_steps(steps, mat):
    need(steps and all(type(s["step_id"]) is int for s in steps),"missing_step_identity")
    n=[s["step_id"] for s in steps]
    need(n==sorted(set(n)), "nonmonotone_step_identity")
    need(all(s["source"] in ("user","agent") for s in steps if s["message"]), "nonpublic_speaker")
    need(all(o["id"] and o["body"] for s in steps for o in s["receipts"] or []),"missing_receipt")
    counts=Counter()
    raw,_=mat["collect"](steps)
    events=[[i,r,walked(b,counts)] for i,r,b in raw]
    users=[(i,b) for i,r,b in events if r=="user"]
    need(users and all(isinstance(b,str) and b.strip() and not RISKS.search(b) for i,b in users),
         "out_of_scope_user_request")
    actions=[(i,b["tool"]) for i,r,b in events if r=="assistant" and isinstance(b,dict)]
    receipts=[(i,b) for i,r,b in events if r=="tool"]
    need(receipts and {t for _,t in actions}<=TOOLS,"out_of_scope_or_missing_tools")
    need(len(actions)==len(receipts)==len(set(b["for"] for _,b in receipts)), "unlinked_actions")
    terminals=[{"event":i,"operation":b["tool"]} for i,b in receipts
               if b["tool"] in ("place_test_order","decline","decline_order","end_task")]
    audit={"published_environment_steps":len(steps),"first_step_id":n[0],"last_step_id":n[-1],
           "step_number_gaps":sum(y-x-1 for x,y in zip(n,n[1:])),"eventless_steps":sum(not(s["message"] or s["calls"] or s["receipts"]) for s in steps),
           "visible_event_count":len(events),"linked_call_count":len(actions),"linked_receipt_count":len(receipts),
           "visible_user_turn_count":len(users),"first_user_event":users[0][0],
           "first_user_sha256":digest(users[0][1]),"all_user_turns_sha256":digest([x[1] for x in users]),
           "terminal_operation_receipts":terminals,"last_event_id":events[-1][0],
           "literal_last_event_is_terminal_operation_receipt":bool(terminals and terminals[-1]["event"]==events[-1][0]),
           "published_sequence_read_in_full":True,"business_goal_completion_assessed":False,
           "native_response_fields_withheld":counts["withheld_nested_fields"]}
    return events,users[0][1],audit

def project(expected, task):
    fixed=root_gate(expected,task)
    import duckdb
    manifest=read(V15/"trace_manifest.json")
    entry,=[r for r in manifest["files"] if r["table"]=="trajectories"]
    asset=CACHE/entry["path"]
    need(asset.stat().st_size==entry["bytes"] and sha(asset)==entry["sha256"],"Archive mismatch")
    q=fixed["Q1"];mat,whole,tables,spec,judge=api()
    state={"task":task,"query":q["episode"],"root_lock":expected,"registered_role":"Q1",
           "heldout_support_bodies_read":0,"source_evaluation_fields_selected":0}
    with duckdb.connect() as db:
        rows=db.execute(SQL,[str(asset),task,q["episode"],q["agent"],q["agent_version"],q["run_id"]]).fetchall()
    try:
        need(len(rows)==1,"nonunique_environment_role")
        ev,goal,audit=inspect_steps(rows[0][0],mat)
        full,common,table,omissions,restored=views(ev,mat,whole,tables)
        binding={"revision":manifest["revision"],"archive_sha256":entry["sha256"],"identity":q,
                 "publisher_task_row_sha256":fixed["publisher_binding"]["role_source_row_sha256"],
                 "publisher_config_sha256":fixed["publisher_binding"]["publisher_config_sha256"]}
        native={"task":task,"query":q["episode"],"objective":goal,"events":ev,"visible_sha256":digest(ev),"source_binding":binding}
        nfile=HERE/"native"/(task+".json"); sfile=HERE/"scoring"/(task+".json")
        state.update(status="ready",native_sha256=emit(nfile,native),table_sha256=emit(sfile,table),
                     projection_audit=audit,raw_allowed_view=measure(full,spec,judge),
                     v30_common_view=measure(common,spec,judge),v31_table=measure(table,spec,judge),
                     restored_common_wire_sha256=hashlib.sha256(wire(common).encode()).hexdigest(),
                     base_catalog_omissions=omissions,restored_compare_events=restored,
                     final_search_filter_censored_rows={k:v for k,v in omissions.items() if k in ("search_omitted_rows","filter_omitted_rows")},
                     reference_scope="Full allowed environment row. Common table reverses to the v30 projection; disclosed search/filter omissions remain.",
                     real_rubric_gate="pending scoring: empty-rubric fit is not final admission")
    except (KeyError,ValueError,AssertionError,IndexError,TypeError) as e:
        allowed={"missing_step_identity","nonmonotone_step_identity","nonpublic_speaker","missing_receipt",
                 "out_of_scope_user_request","out_of_scope_or_missing_tools","unlinked_actions",
                 "embedded_nonpublic_marker","nonunique_environment_role"}
        state.update(status="ineligible_or_projection_missing",reason=str(e) if str(e) in allowed else type(e).__name__)
    proof=emit(HERE/"admission"/(task+".json"),state)
    print(task,state["status"],proof)

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="stage",required=True)
    sub.add_parser("freeze")
    p=sub.add_parser("project");p.add_argument("--task",required=True);p.add_argument("--registration-sha",required=True)
    args=parser.parse_args()
    if args.stage=="freeze":freeze()
    else:project(args.registration_sha,args.task)
