"""Check one frozen public task offline. Optional browser replay uses disposable SQLite."""
import argparse
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import build_opener, ProxyHandler, Request

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from lab.service import Lab
from server import Handler

TASK = "tau-retail-0"
RUBRIC = "rubric_36d00efac5234e1b"
RUN = "run_51088fc9da7c4caf"
ARCHIVE = "research-20261103T121101208860Z-09443a2e64913a47"
ARCHIVE_SHA = "ba69a06bd4d059dd28829aaab784f185e9dde1a7e8b1e07c2b6cddea96102e91"


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",",":")).encode()


def verify_source():
    archives = ROOT/"experiments"/"archives"
    manifest = json.loads((archives/(ARCHIVE+".manifest.json")).read_bytes())
    blob = (archives/manifest["archive_file"]).read_bytes()
    assert digest(blob) == manifest["archive_sha256"] == ARCHIVE_SHA
    raw = gzip.decompress(blob)
    assert digest(raw) == manifest["uncompressed_json_sha256"]
    archive = json.loads(raw)
    source, = archive["source_inputs"]["visible_public_datasets"]
    assert digest((ROOT/source["file"]["path"]).read_bytes()) == source["file"]["sha256"]
    records = [r for r in archive["processed_research"]["objects"] if r["task_id"] == TASK and r["kind"] in {"rubric","run","annotation"}]
    annotation, = [r for r in records if r["kind"] == "annotation"]
    by_id = {r["id"]:r["payload"] for r in records}
    rubric, run = by_id[RUBRIC], by_id[RUN]
    selection = rubric["selection"]
    assert rubric["frozen"] and rubric["mode"] == run["mode"] == "live" and run["rubric_id"] == RUBRIC
    assert selection["method"] == "coverage" and len(selection["selected_ids"]) == 2
    task, = [t for t in source["tasks"] if t["id"] == TASK]
    tracks = {t["id"]:t for t in task["trajectories"]}
    query = tracks[run["trajectory_id"]]
    assert all(tracks[s]["role"] == "support" for s in selection["selected_ids"]) and query["role"] == "query"
    stages = [c["call_id"] for c in rubric["cost"]["calls"]] + [run["execution_id"]]
    io = archive["provider_io"]
    requests = {r["id"]:r["payload"] for r in io["requests"] if r["id"] in stages and r["task_id"] == TASK}
    responses = {r["id"]:r["payload"] for r in io["responses"] if r["id"] in stages and r["task_id"] == TASK}
    assert [requests[k]["phase"] for k in stages] == ["rubric_generation","rubric_check","evaluation"]
    inputs = [json.loads(requests[k]["request"]["messages"][-1]["content"]) for k in stages]
    answers = [json.loads(responses[k]["response"]["choices"][0]["message"]["content"]) for k in stages]
    gen, check, score = inputs
    assert set(gen) == {"feature_source","relations","support_trajectories","task"}
    assert [t["id"] for t in gen["support_trajectories"]] == selection["selected_ids"]
    assert all(t["steps"] == tracks[t["id"]]["steps"] for t in gen["support_trajectories"])
    assert set(check) == {"proposed","requirements","task"} and check["proposed"] == answers[0]
    for tid, tr in tracks.items():
        if tr["role"] == "query":
            assert tid.encode() not in canonical(gen) + canonical(check)
    assert set(score) == {"criteria","task","trajectory"}
    assert score["trajectory"] == {"id":query["id"],"steps":query["steps"]}
    assert score["criteria"] == rubric["criteria"]
    for criterion, archived in zip(answers[1]["criteria"], rubric["criteria"], strict=True):
        assert criterion == archived or ({k:v for k,v in criterion.items() if k != "source"} == {k:v for k,v in archived.items() if k != "source"} and criterion["source"].strip('“”"') == archived["source"])
    assert answers[2]["judgments"] == {r["criterion_id"]:{k:v for k,v in r.items() if k != "criterion_id"} for r in run["judgments"]}
    events = {e["id"]:e for e in query["steps"]}
    assert all(e in events for j in run["judgments"] for e in j["evidence"])
    witness, = [j for j in run["judgments"] if j["criterion_id"] == "C18"]
    assert witness["evidence"] == ["e038","e039"] and events["e039"]["content"] == "Error: non-delivered order cannot be returned"
    receipt = {
        "task":TASK, "archived_source_sha256":source["file"]["sha256"], "archive_sha256":ARCHIVE_SHA,
        "original_db_exists":(ROOT/"var/lab.sqlite3").exists(),
        "support_count":sum(t["role"]=="support" for t in tracks.values()), "query_count":sum(t["role"]=="query" for t in tracks.values()),
        "selection":{k:selection[k] for k in ("id","method","budget","seed","selected_ids")},
        "rubric":RUBRIC, "draft_criteria":len(answers[0]["criteria"]), "frozen_criteria":len(rubric["criteria"]),
        "generation_model":rubric["model"],"rubric_cache_hit":rubric["cached"],
        "run":RUN,"query":query["id"],"judgments":len(run["judgments"]),
        "all_judgment_pointers_resolved":True,"archived_stage_ids":stages,"witness":witness,
        "native_action":events["e038"]["tool_name"],"native_receipt":events["e039"]["content"]}
    return [annotation, next(r for r in records if r["id"]==RUBRIC),next(r for r in records if r["id"]==RUN)], receipt


class ReplayHandler(Handler):
    def do_POST(self):
        if urlsplit(self.path).path != "/api/select":
            return self.respond({"error":"read_only_replay"},403)
        return super().do_POST()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--browser",action="store_true",help="run headless Chrome through the four UI tabs")
    p.add_argument("--serve",action="store_true",help="keep disposable demo available on a temporary loopback port")
    args=p.parse_args()
    records, result = verify_source()
    with tempfile.TemporaryDirectory(prefix="rubric-demo-") as tmp, ThreadingHTTPServer(("127.0.0.1",0),ReplayHandler) as server:
        server.lab=Lab(ROOT, Path(tmp)/"sandbox.sqlite3")
        server.lab.model.disabled_reason="本端口仅回放已归档的一个开发任务，历史账本未载入。"
        def no_calls(*args,**kwargs):
            raise RuntimeError("Model access blocked in replay")
        server.lab.model.complete=no_calls
        addr="http://127.0.0.1:"+str(server.server_port)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        client=build_opener(ProxyHandler({}))
        def get(path):
            with client.open(addr+path,timeout=30) as response:
                return json.load(response)
        try:
            path="/api/"
            assert get(path+"rubrics?task_id="+TASK)["rubrics"]==[]
            assert get(path+"runs?task_id="+TASK)["runs"]==[]
            assert get(path+"status")["api_disabled"]
            initial_task=get(path+"tasks/"+TASK)
            result["clean_database"]={
                "support_trajectories":sum(t["role"]=="support" for t in initial_task["trajectories"]),
                "query_trajectories":sum(t["role"]=="query" for t in initial_task["trajectories"]),
                "coverage_inputs_ready":bool(initial_task.get("requirements") and all(t.get("features") for t in initial_task["trajectories"] if t["role"]=="support")),
                "saved_rubrics":0, "saved_runs":0}
            for record in records:
                server.lab.store.put(record["kind"],record["payload"])
            task=get(path+"tasks/"+TASK)
            assert task.get("annotation_provenance") and get(path+"rubrics?task_id="+TASK)["rubrics"][0]["id"]==RUBRIC
            assert get(path+"runs?task_id="+TASK)["runs"][0]["id"]==RUN
            selected={k:result["selection"][k] for k in ("method","budget","seed")}
            req=Request(addr+path+"select",data=json.dumps(dict(task_id=TASK,**selected)).encode(),headers={"Content-Type":"application/json"})
            with client.open(req,timeout=30) as response:
                calculated=json.load(response)
            assert calculated["selected_ids"] == result["selection"]["selected_ids"]
            result["calculated_pair_equals_snapshot"]=True
            if args.browser:
                proc=subprocess.run(["node",str(HERE/"clicks.mjs"),addr,tmp],capture_output=True,text=True,timeout=100)
                if proc.returncode:
                    raise RuntimeError("Browser replay failed: "+proc.stderr)
                result["browser"]=json.loads(proc.stdout)
            print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2),flush=True)
            if args.serve:
                print(f"临时回放 {addr}；选择公开零售任务 0。按 Ctrl+C 关闭。",flush=True)
                try:
                    thread.join()
                except KeyboardInterrupt:
                    pass
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
