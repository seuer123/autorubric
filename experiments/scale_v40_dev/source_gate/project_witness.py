"""Scope-limited transparent projection of the four registered Notion message files."""
import json
import re
from collections import Counter
from pathlib import Path
from witness_input import H, read, digest, checked, sources

OUT = H / "witness"
ROLES = ("S1", "S2", "S3", "Q1")
UUID = re.compile(r"(?i)(?<![a-z0-9])(?:[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|[0-9a-f]{32})(?![a-z0-9])")
CATEGORIES = ("Clothes", "Electronics", "Essentials", "Miscellaneous", "Shoes", "Toiletries")
WRITES = {"API-patch-page", "API-patch-block-children", "API-update-a-block"}


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def write(path, obj):
    path.write_bytes((json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode())


def alias(x):
    return "obj-" + digest(x.replace("-", "").lower().encode())[:16]


def clean(s):
    s = re.sub(r"https?://[^\s)>\]]+", "[link]", s)
    s = re.sub(r"\b[^\s@]+@[^\s@]+\.[^\s@]+", "[email]", s)
    return UUID.sub(lambda m: alias(m[0]), s)


def text_fragments(parts, task_specific=False):
    fragments = []
    for part in parts:
        txt = clean(part.get("plain_text", part.get("text", {}).get("content", "")))
        if task_specific and not any(k in txt.lower() for k in ("packing", *[x.lower() for x in CATEGORIES])):
            txt = "[unrelated text omitted]" if txt else ""
        fragment = {"text": txt}
        if "bold" in part.get("annotations", {}):
            fragment["bold"] = part["annotations"]["bold"]
        fragments.append(fragment)
    return fragments


def properties(p):
    out = {}
    if "Packed" in p and "checkbox" in p["Packed"]:
        out["Packed"] = p["Packed"]["checkbox"]
    if "Quantity" in p and "number" in p["Quantity"]:
        out["Quantity"] = p["Quantity"]["number"]
    if "Name" in p and "title" in p["Name"]:
        out["Name"] = "".join(x["text"] for x in text_fragments(p["Name"]["title"]))
    if "Type" in p and "multi_select" in p["Type"]:
        out["Type"] = [clean(x["name"]) for x in p["Type"]["multi_select"]]
    return out


def parent(p):
    return {k: alias(v) for k,v in p.items() if k.endswith("_id") and isinstance(v,str)}


def item(d):
    kind, typ = d.get("object"), d.get("type")
    out = {"object": kind} if kind else {}
    if kind == "error":
        return {"object": "error", "code": d.get("code"), "status": d.get("status")}
    if kind == "user":
        return {"object": "user", "identity_withheld": True}
    if "id" in d:
        out["id"] = alias(d["id"])
    if d.get("parent"):
        out["parent"] = parent(d["parent"])
    if kind == "page" and "properties" in d:
        out["properties"] = properties(d["properties"])
    if kind == "database":
        title = "".join(p["text"] for p in text_fragments(d.get("title", []),True))
        out["title"] = title
    if isinstance(typ, str) and (kind == "block" or typ in d):
        out["type"] = typ
        b = d.get(typ,{})
        if isinstance(b,dict):
            if "rich_text" in b:
                out["rich_text"] = text_fragments(b["rich_text"], True)
            if "title" in b and isinstance(b["title"],str):
                out["title"] = b["title"] if "packing" in b["title"].lower() else "[unrelated title omitted]"
    return out


def arguments(d):
    out = {}
    for k,v in d.items():
        if k.endswith("_id") or k in ("after","start_cursor"):
            out[k] = alias(v) if isinstance(v,str) else v
        elif k == "children":
            out[k] = [item(x) for x in v]
        elif k == "properties":
            out[k] = properties(v)
        elif k == "type" and isinstance(v,dict):
            out[k] = [item({"type": t, t:b}) for t,b in v.items()]
        elif k in ("query","filter","filter_properties","page_size"):
            out[k] = json.loads(clean(json.dumps(v,ensure_ascii=False)))
        else:
            raise ValueError("unexpected call field: " + k)
    return out


def receipt(x):
    carrier = json.loads(x["output"])
    envelope = json.loads(carrier["text"])
    assert carrier["type"] == "text" and len(envelope["content"]) == 1
    payload = json.loads(envelope["content"][0]["text"])
    assert isinstance(payload,dict)
    if payload.get("object") == "list":
        primary = {"object":"list", "has_more":payload["has_more"],
                   "next_cursor_present":bool(payload.get("next_cursor")),
                   "results":[item(v) for v in payload["results"]]}
    else:
        primary = item(payload)
    return {"mcp_is_error":envelope["isError"], "native":primary}


def project(role, desc):
    raw = read(role)
    calls, used, view, assistants = {}, set(), [], []
    operations, inventory, blocks, writes = [], [], [], []
    last = None
    for i,x in enumerate(json.loads(raw)):
        e = f"m{i:03}"
        typ = x.get("type")
        if x.get("role") == "user":
            assert x["content"].strip().startswith(desc)
            view.append([e,"user",x["content"]])
        elif typ == "function_call":
            assert x["call_id"] not in calls
            n = x["name"]
            a = arguments(json.loads(x["arguments"]))
            calls[x["call_id"]] = (e,n,a)
            view.append([e,"call",{"name":n,"arguments":a}])
            if n in WRITES:
                writes.append((i,n))
        elif typ == "function_call_output":
            key = x["call_id"]
            assert key in calls and key not in used
            used.add(key)
            ce,n,a = calls[key]
            r = receipt(x)
            p = r["native"]
            view.append([e,"tool",{"for":ce,"name":n,**r}])
            operations.append({"event":e,"call":ce,"name":n,"native_object":p["object"],"mcp_is_error":r["mcp_is_error"]})
            if n == "API-post-database-query" and p["object"]=="list":
                values = [[v["id"],v["properties"]] for v in p["results"]]
                assert all(all(k in v for k in ("Packed","Type","Name")) for _,v in values)
                inventory.append({"event":e,"call":ce,"scope":a["database_id"],"rows":len(values),
                    "has_more":p["has_more"],"complete_single_page":not p["has_more"] and not a.get("start_cursor"),
                    "row_values_sha256":digest(encoded(sorted((v for _,v in values),key=encoded))),
                    "ids_and_values_sha256":digest(encoded(sorted(values,key=encoded)))})
            if n == "API-get-block-children" and p["object"]=="list":
                blocks.append({"event":e,"call":ce,"scope":a["block_id"],"has_more":p["has_more"],
                     "ordered_blocks":len(p["results"]),"ordered_projection_sha256":digest(encoded(p["results"]))})
            last = {"event":e,"call":ce,"name":n,"native_object":p["object"],"receipt_projection_sha256":digest(encoded(r))}
        elif x.get("role") == "assistant" and typ == "message":
            parts = [clean(z["text"]) for z in x["content"] if z["type"]=="output_text"]
            assert len(parts)==len(x["content"])
            view.append([e,"assistant","\n".join(parts)])
            assistants.append(e)
        else:
            raise ValueError("unexpected envelope; no nonpublic item retained")
    assert len(calls)==len(used) and sum(r[1]=="user" for r in view)==1
    rr = {"task":checked()["task"],"role":role,"source":{"git_blob":sources()[role][0]["git_blob"],"bytes":len(raw),"sha256":digest(raw)},
          "objective":desc,"view":{"id":role,"events":view}}
    first_write = min(i for i,_ in writes)
    last_row_write = max(i for i,n in writes if n=="API-patch-page")
    assert int(inventory[0]["event"][1:])<first_write
    stats={"role":role,"raw_records":len(view),"source":rr["source"],"public_user_sha256":digest(view[0][2].encode()),
           "calls":len(calls),"paired_receipts":len(used),"mcp_error_count":sum(o["mcp_is_error"] for o in operations),
           "native_error_count":sum(o["native_object"]=="error" for o in operations),
           "native_error_events":[o["event"] for o in operations if o["native_object"]=="error"],
           "operations":dict(Counter(o["name"] for o in operations)),"assistant_messages":assistants,
           "first_write_call":f"m{first_write:03}","database_snapshots":inventory,"block_readbacks":blocks,
           "complete_database_reread_after_last_item_write":[r["event"] for r in inventory if int(r["call"][1:])>last_row_write and r["complete_single_page"]],
           "block_reread_after_all_write_attempts":[r["event"] for r in blocks if int(r["call"][1:])>max(i for i,n in writes)],
           "last_environment_observation":last,"whole_final_environment_attested":False,"view_sha256":digest(encoded(view))}
    return rr,stats


def run():
    OUT.mkdir(exist_ok=True)
    desc = read("description").decode().strip()
    records = {}
    for role in ROLES:
        p, stats = project(role,desc)
        write(OUT/(role+".json"),p)
        records[role] = stats
    results = list(records.values())
    first = [x["database_snapshots"][0] for x in results]
    body_digests = {p["source"]["sha256"] for p in results}
    assert len(body_digests)==4
    write(OUT/"summary.json",{"task":checked()["task"],"roles":records,"registration_sha256":digest((H/"witness_registration.lock.json").read_bytes()),
        "total_raw_bytes_including_description":sum(s["source"]["bytes"] for s in results)+len(read("description")),
        "description_sha256":digest(read("description")),"identical_exact_user_turns":len({x["public_user_sha256"] for x in results})==1,
        "initial_db_observed_before_first_write_all":True,"all_initial_database_scopes_equal":len({x["scope"] for x in first})==1,
        "all_initial_semantic_snapshot_signatures_equal":len({x["row_values_sha256"] for x in first})==1,
        "all_initial_object_and_value_signatures_equal":len({x["ids_and_values_sha256"] for x in first})==1,
        "all_initial_snapshots_single_complete":all(x["complete_single_page"] for x in first),
        "unique_visible_history_sha256":len({x["view_sha256"] for x in results}),
        "separately_bound_call_receipts":sum(x["paired_receipts"] for x in results),"official_outcome_read":False})
    files = [OUT/(s+".json") for s in ROLES]+[OUT/"summary.json",OUT/"README.md",H/"project_witness.py",H/"witness_input.py",H/"witness_registration.lock.json"]
    write(OUT/"witness.lock.json",{"path_base":"source_gate","files":{str(p.relative_to(H)):digest(p.read_bytes()) for p in files}})


if __name__=="__main__":
    run()
