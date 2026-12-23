"""Read only repository trees, metadata, and allowlisted generic code/docs. Never execute upstream code."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
TOOL = HERE.parent
V1 = TOOL.parents[2] / "scale_v1" / "tool"
REPO = "https://github.com/sierra-research/tau-bench"
API = "https://api.github.com/repos/sierra-research/tau-bench"
RAW = "https://raw.githubusercontent.com/sierra-research/tau-bench"
PUB = "7362a1708d720a4d697d042f21fd8637ea144c3b"
PIN = "59a200c6d575d595120f1cb70fea53cef0632f6b"
CODE = [
    "README.md", "run.py", "tau_bench/types.py", "tau_bench/envs/__init__.py", "tau_bench/envs/base.py",
    "tau_bench/envs/airline/env.py", "tau_bench/envs/retail/env.py",
    "tau_bench/envs/airline/data/__init__.py","tau_bench/envs/retail/data/__init__.py",
    "tau_bench/agents/tool_calling_agent.py","tau_bench/agents/chat_react_agent.py","tau_bench/agents/few_shot_agent.py",
]
INPUTS = [("airline","flights"),("airline","reservations"),("airline","users"),
          ("retail","orders"),("retail","products"),("retail","users")]
TREES_ONLY = [f"tau_bench/envs/{d}/data/{n}.json" for d,n in INPUTS]
TREES_ONLY += [f"tau_bench/envs/{d}/{f}" for d in ("airline","retail") for f in ("tasks_test.py","wiki.md")]
LOGS = [f"historical_trajectories/{m}-{d}.json" for m in ("gpt-4o","sonnet-35-new") for d in ("airline","retail")]


def h(raw):
    return hashlib.sha256(raw).hexdigest()


def gitblob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()


def capture(cache, name, url, online):
    f=cache/name
    if not f.exists():
        if not online: raise ValueError("Requested metadata or generic code missing in offline cache")
        req=Request(url,headers={"User-Agent":"tau-protocol-source-audit"})
        f.write_bytes(urlopen(req, timeout=30).read())
    return f.read_bytes()


def audit(cache, online):
    cache.mkdir(parents=True,exist_ok=True)
    src={}
    versions={}
    code_blobs=[]
    for c,cf,tf,prefix in [(PUB,"publication-commit.json","publication-tree.json","published__"),(PIN,"commit.json","tree.json","")]:
        commit=json.loads(capture(cache,cf,f"{API}/git/commits/{c}",online))
        treeid=commit["tree"]["sha"]
        assert commit["sha"]==c
        tree=json.loads(capture(cache,tf,f"{API}/git/trees/{treeid}?recursive=1",online))
        assert not tree["truncated"] and tree["sha"]==treeid
        versions[c]={"commit_time_utc":commit["committer"]["date"],"tree":treeid,"link":f"{REPO}/commit/{c}",
                      "files":{r["path"]:r["sha"] for r in tree["tree"] if r["type"]=="blob"}}
        for rel in CODE+(["tau_bench/run.py"] if c==PIN else []):
            raw=capture(cache,prefix+rel.replace("/","__"),f"{RAW}/{c}/{rel}",online)
            assert gitblob(raw)==versions[c]["files"][rel]
            src[c,rel]=raw.decode()
            code_blobs.append({"revision":c,"path":rel,"git_blob":gitblob(raw),"sha256":h(raw)})
    archive_meta={r["path"]:r for r in json.loads((V1/"source_manifest.json").read_bytes())}
    archive_history={}
    for rel in LOGS:
        q=urlencode({"sha":PIN,"path":rel,"per_page":100})
        history=json.loads(capture(cache,"history-"+rel.rsplit("/",1)[1],f"{API}/commits?{q}",online))
        assert len(history)==1 and history[0]["sha"]==PUB
        obj=archive_meta[rel]
        assert obj["commit_sha"]==PIN and obj["git_blob_sha"]==versions[PIN]["files"][rel]
        assert obj["git_blob_sha"]==versions[PUB]["files"][rel] and obj["git_blob_verified"]
        archive_history[rel]={"publication":PUB,"git_blob":obj["git_blob_sha"],"prior_verified_sha256":obj["sha256"]}
    comparable={}
    for rel in TREES_ONLY:
        a,b=(versions[c]["files"][rel] for c in (PUB,PIN))
        comparable[rel]={"publication_git_blob":a,"pinned_git_blob":b,"identical":a==b}
    anchors={}
    def anchor(c,p,phrases):
        lines=src[c,p].splitlines()
        anchors.setdefault(c,{})[p]=[next(i for i,l in enumerate(lines,1) if phrase in l) for phrase in phrases]
    for c in (PUB,PIN):
        run="run.py" if c==PUB else "tau_bench/run.py"
        anchor(c,run,["for i in range(","def _run(idx:","isolated_env = get_env(","task_index=idx","res = agent.solve(","task_id=idx","trial=i"])
        anchor(c,"tau_bench/envs/base.py",["self.data = data_load_func()","def reset(","self.data = self.data_load_func()","self.task = self.tasks[task_index]","self.user.reset(instruction=self.task.instruction)"])
        anchor(c,"tau_bench/envs/__init__.py",["def get_env(","if env_name","task_split=task_split","task_index=task_index"])
        for d in ("airline","retail"):
            anchor(c,f"tau_bench/envs/{d}/env.py",["match task_split:",f"tau_bench.envs.{d}.tasks_test import","data_load_func=load_data","task_index=task_index"])
            anchor(c,f"tau_bench/envs/{d}/data/__init__.py",["def load_data()"]+[f'"{n}.json"' for dom,n in INPUTS if dom==d])
        for p in ["tau_bench/agents/tool_calling_agent.py","tau_bench/agents/chat_react_agent.py","tau_bench/agents/few_shot_agent.py"]:
            anchor(c,p,["def solve(","env.reset(task_index=task_index)"])
        schema=ast.parse(src[c,"tau_bench/types.py"])
        result=next(n for n in schema.body if isinstance(n,ast.ClassDef) and n.name=="EnvRunResult")
        fields={n.target.id for n in result.body if isinstance(n,ast.AnnAssign)}
        assert fields=={"task_id","trial","info","traj","reward"}
        versions[c]["run_record_dedicated_fields"]=sorted(fields)
    anchor(PIN,"README.md",["rewritten","historical trajectories for the airline and retail"])
    structural=json.loads((TOOL/"structure.json").read_bytes())
    assert len(structural["rows"])==47 and all(
        r["checks"]["same_archive_task_id_and_registry_membership"]=="directly_verified" and
        r["checks"]["six_unique_execution_locators_and_visible_hashes"]=="directly_verified"
        for r in structural["rows"])
    for v in versions.values():v.pop("files")
    return {"scope":"Read repository metadata, allowlisted generic code/docs and an already sealed status-only artifact. Formal archive payloads, task-definition bodies, fixture bodies, labels and model outputs never opened.",
            "archive_pairing_unit":"domain + official archive task_id + source-model filename + trial + source record and visible transcript hashes; declared split/semantic initial scenario equivalence cannot be inferred from idx alone.",
            "previous_status_table_sha256":h((TOOL/"structure.json").read_bytes()),
            "versions":versions,"verified_code_blobs":code_blobs,"line_anchors":anchors,
            "archive_path_history":archive_history,"tree_only_version_comparison":comparable,
            "evidence_levels":[
              {"level":"公开确定性环境规范","status":"verified_for_two_source_versions","basis":"fresh environment per task/trial; solve resets by the supplied index; reset reloads per-domain local JSON fixtures and passes the chosen task instruction to the user simulator. The reset database is deterministic for fixed file contents; natural utterances, policy adherence and model outputs remain free to differ."},
              {"level":"归档标签/试次与版本关联","status":"archive_identity_verified_generation_revision_unobserved","basis":"All four logs were committed together; same git blobs at both versions. The archived 47 task IDs retain four plus two distinct traces with fixed provenance. The packaging and pinned versions share a reset design, but their users fixtures and test task files differ; exact change by task not inspected."},
              {"level":"实际历史运行态","status":"no_per_run_reset_attestation_observed","basis":"Generic result schema has no dedicated field for initial fixture hash, split, code revision, snapshot, seed or deployed model identity. Its info field is unconstrained and was not opened. Repository co-publication is not an execution receipt. Lack of such an attestation limits assertions about identical historical initial states, not descriptive reuse of same-index natural executions."}]}

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("cache",type=Path);parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--out",type=Path,default=HERE/"evidence.json");args=parser.parse_args()
    result=(json.dumps(audit(args.cache,args.fetch),indent=2,ensure_ascii=False)+"\n").encode()
    if args.out.exists():assert args.out.read_bytes()==result
    else:args.out.write_bytes(result)
    print("Three evidence levels verified from public code/metadata. Evidence SHA256",h(result))
