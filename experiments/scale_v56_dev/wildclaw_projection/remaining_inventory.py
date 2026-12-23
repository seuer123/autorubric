"""Count ordinary, as-yet-unopened task identities from directory metadata, without assigning roles."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / "scale_v55_dev"
PIN = {"traces":"f2cafb4e53d0f5ae8edd2097c3b60276ecf2d04f","fixtures":"9de43d88f7ccba3a246d61b38f05a5a4e4d95ccf","definitions":"3d22dcf20b2cba1b56f2784cc0265ef566ef6402"}
PRIOR_SHA = "5ae12b5a2d3e1ad36dfb747bbe4ca1fa403ab2b9255b3139bde7fa3abcf1bd2f"
P,S,R,M="01_Productivity_Flow","03_Social_Interaction","04_Search_Retrieval","05_Creative_Synthesis"
# Kept separate because outputs and the kinds of evidence needed differ.
ORDINARY = {
    P:{1:"research documents",2:"research documents",4:"research documents",5:"research documents",7:"public contributor inventory"},
    S:{n:"social/office communication" for n in [1,2,3,5,6]},
    R:{n:"research, search and synthesis" for n in [1,2,3,4,5,6,7,8,9]},
    M:{1:"document reporting",4:"document reporting",5:"structured document extraction",7:"document conversion",9:"document conversion"},
}
ADJACENT = {
    (P,8):"visual file labeling; distinct image input archive and label-map blueprint",
    (M,3):"creative asset generation", (M,6):"creative image production", (M,10):"image editing",
    (M,11):"audio localization",
}
PARKED={(P,9):"crawl target and output semantics insufficiently specific from the title; do not assume an ordinary service",
        (R,10):"code/library tracing",(R,11):"repository lookup without an identified document deliverable",
        (M,2):"video highlights rather than an office deliverable",(M,8):"website construction"}
def js(f):
    return json.loads(f.read_bytes())
def sha(b):
    return sha256(b).hexdigest()
def dumps(v):
    return json.dumps(v,sort_keys=True,indent=2,ensure_ascii=False)+"\n"
def run_sha(v):
    return sha(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def provenance():
    path=OLD/"wildclaw_support/registration.json"
    assert sha(path.read_bytes())==PRIOR_SHA
    reg=js(path)
    p=OLD/"public_supply/index.json"
    assert sha(p.read_bytes())==reg["source_index_sha256"]
    idx=js(p)
    assert idx["sources"]==reg["sources"]
    return idx,sorted(r["task_id"] for r in reg["roles"])

def refresh():
    idx,exposed=provenance()
    def query(k):
        url=idx["sources"][k]
        assert PIN[k] in url and ("/revision/" in url or "/git/trees/" in url)
        with urlopen(Request(url,headers={"User-Agent":"directory-only-census"}),timeout=20) as res:
            return k,json.load(res)
    with ThreadPoolExecutor(3) as pool:
        docs=dict(pool.map(query,PIN))
    assert all(docs[k]["sha"]==PIN[k] for k in ('fixtures','traces'))
    assert docs["definitions"]["sha"]==PIN["definitions"] and not docs["definitions"]["truncated"]
    roles=defaultdict(dict)
    for f in docs["traces"]["siblings"]:
        paths=f["rfilename"].split("/")
        if len(paths)==3 and paths[0]=="traces" and paths[2].endswith(".jsonl"):
            key=paths[2][:-6]
            assert paths[1] not in roles[key]
            roles[key][paths[1]]=[f["blobId"],f["size"]]
    allsig=sorted((sha(t.encode()),sorted((m,blob,size) for m,(blob,size) in models.items())) for t,models in roles.items())
    assert run_sha(allsig)==idx["all_task_identity_model_blob_size_digest"]
    fixtures=docs["fixtures"]["siblings"]
    definitions={v["path"]:v for v in docs["definitions"]["tree"] if v["type"]=="blob"}
    kept=[];category_counts=Counter()
    for key,models in sorted(roles.items()):
        group,stub=key.split("_task_",1)
        category_counts[group]+=1
        if group not in (P,S,R,M):
            continue
        prefix=f"workspace/{group}/task_{stub}/"
        refs=defaultdict(list)
        for f in fixtures:
            if not f["rfilename"].startswith(prefix):
                continue
            relative=f["rfilename"][len(prefix):]
            parts=relative.split("/")
            if len(parts)<2 or not f["size"] or any(x.startswith(".") for x in parts):
                continue
            refs[parts[0]].append({"relative_path":relative,"bytes":f["size"],"git_blob":f["blobId"]})
        defn="tasks/"+group+"/"+key+".md";record=definitions[defn]
        kept.append({"task":key,"definition":[defn,record["sha"],record["size"]],
                     "model_blobs_bytes":models,
                     "expected_files":refs["gt"],
                     "init_files_count":len(refs["exec"]),
                     "init_git_blobs":sorted({v["git_blob"] for v in refs["exec"]}),
                     "other_directories":{k:len(v) for k,v in refs.items() if k not in ("gt","exec") and v}})
    return {"revisions":PIN,"sources":idx["sources"],"category_counts":dict(category_counts),"excluded_previously_open":exposed,
            "complete_role_manifest_digest":run_sha(allsig),"rows":kept}

def classify(basis):
    idx,exposed=provenance()
    assert basis["excluded_previously_open"]==exposed and basis["complete_role_manifest_digest"]==idx["all_task_identity_model_blob_size_digest"]
    anchors={v["model"]:v["provider"] for v in idx["candidate_rows"][0]["proposed_roles"].values()}
    assert len(set(anchors.values()))==5
    rows=[]; totals=Counter()
    for r in basis["rows"]:
        key=r["task"]
        cat,stub=key.split("_task_",1); n=int(stub.split("_",1)[0])
        available=r["model_blobs_bytes"]
        assert len(available)==len({v[0] for v in available.values()})==12 and all(v[1]>0 for v in available.values())
        assert all(m in available for m in anchors) and r["definition"][2]>0
        expected=r["expected_files"]
        different=[f for f in expected if f["git_blob"] not in r["init_git_blobs"]]
        assert all(f["bytes"]>0 for f in expected)
        if key in exposed:
            category,scope="previously_open","one of v55 four"
        elif n in ORDINARY.get(cat,{}):
            scope=ORDINARY[cat][n]
            category="ordinary_with_blueprint" if different else "ordinary_without_separate_blueprint"
        elif (cat,n) in ADJACENT:
            scope=ADJACENT[(cat,n)]
            category="adjacent_with_blueprint" if different else "adjacent_without_distinct_blueprint"
        else:
            category,scope="parked_or_out_of_scope",PARKED[(cat,n)]
        totals[category]+=1
        rows.append({"task":key,"status":category,"title_scope":scope,"distinct_models":len(available),
                     "demonstrable_distinct_providers_at_least":len(anchors),"within_task_4S1Q_structurally_feasible":True,
                     "nonplaceholder_gt":len(expected),"gt_with_distinct_git_blob_from_exec":len(different),
                     "exec_files":r["init_files_count"]})
    assert len(rows)==38 and len(exposed)==4 and sum(basis["category_counts"].values())==60
    other={k:v for k,v in basis["category_counts"].items() if k not in (P,S,R,M)}
    return {"author_release_coverage":basis["category_counts"],"out_of_scope_whole_categories":other,"totals_in_four_reviewed_categories":dict(totals),
            "ordinary_by_scope":dict(Counter(r["title_scope"] for r in rows if r["status"]=="ordinary_with_blueprint")),
            "rows":rows,"enrolled":0,"observed_source_run_end_states":0,"new_bodies_or_ratings_opened":0}

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-metadata",action="store_true")
    args=parser.parse_args()
    print(dumps(refresh() if args.refresh_metadata else classify(js(HERE/"remaining_inventory_basis.json"))),end="")
