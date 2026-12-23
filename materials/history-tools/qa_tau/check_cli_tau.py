"""Three scripted smoke cases with a loopback HTTP endpoint and real pinned tau-bench tools."""
from pathlib import Path
from threading import Thread
from http.server import BaseHTTPRequestHandler, HTTPServer
from tempfile import TemporaryDirectory
import json
import argparse
import sys

ap = argparse.ArgumentParser()
ap.add_argument("--upstream", type=Path, default=Path("/tmp/auto-tau-bench-upstream"))
ap.add_argument("--repo", type=Path, default=Path("/Users/wangxiangyuan/Desktop/autorubric"))
opts = ap.parse_args()
sys.path.insert(0, str(opts.repo))
from trajectory_pipeline.__main__ import main
from trajectory_pipeline import tau
from trajectory_pipeline.protocol import PACKAGE, read, write, prepare
from trajectory_pipeline.collector import saved

def action(name, **kwargs):
    return json.dumps({"name":name, "arguments":kwargs})

with (opts.upstream / "tau_bench/envs/airline/data/reservations.json").open() as f:
    initial_id = next(iter(json.load(f)))
update = dict(user_id="yusuf_rossi_9620", address1="1 Test St", address2="", city="Test City",
              state="CA", country="USA", zip="12345")
cases = {
    "tau-airline-0": ([
        action("transfer_to_human_agents", summary=None),
        action("get_reservation_details", reservation_id="not-found"),
        action("list_all_airports"),
        action("respond", content="Your request was reviewed."),
    ], "finished", 1, 2),
    "tau-airline-1": ([action("cancel_reservation", reservation_id=initial_id)] * 30,
                      "context_limit", 0, None),
    "tau-retail-0": ([
        action("modify_user_address", **dict(update, address1=None)),
        action("modify_user_address", **update),
        action("get_user_details", user_id=update["user_id"]),
        action("transfer_to_human_agents", summary="Transfer test"),
    ], "finished", 1, 3),
}

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        return
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        model = payload["model"]
        if model == "scripted-customer":
            assert len(payload["messages"]) <= 4
            answer = "Hello" if len(payload["messages"]) == 2 else "###STOP###"
        else:
            assert model == "scripted-agent"
            assert "Private scenario" not in json.dumps(payload["messages"])
            answer = next(self.server.answers)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"model":model,"choices":[
            {"message":{"content":answer},"finish_reason":"stop"}]}).encode())

with TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1",0), Handler) as server:
    worker = Path(tmp)
    options = {"source_dir":str(opts.upstream)}
    data = prepare("tau", options, worker / "tau.json")
    tasks = {task["id"]:task for task in data["tasks"]}
    conn = {"base_url":"http://127.0.0.1:%d/v1"%server.server_port}
    write(worker/"worker.json", {"connections":{"simulator":conn,"local":conn},"tau":options})
    plan = read(PACKAGE/"experiment.json")
    plan["models"] = {"script":{"model":"scripted-agent","role":"support","temperature":0.1},
                      "unused":{"model":"unused","role":"query","temperature":0.1}}
    plan["simulator"] = {"model":"scripted-customer","temperature":0}
    write(worker/"plan.json", plan)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    for case, (sequence,status,errors,accepted) in cases.items():
        server.answers = iter(sequence)
        out = worker/case
        cmd = ["run","--domain","tau","--model","script","--task",case,
               "--worker",str(worker/"worker.json"),"--plan",str(worker/"plan.json"),
               "--data",str(worker),"--out",str(out)]
        assert main(cmd) == 0
        path, = (out/"records").glob("*.json")
        item = saved(path,read(path)["job"])
        assert "Private scenario" not in json.dumps(item)
        assert item["status"] == status
        assert item["invalid_actions"] == errors
        count = tau.verify_tool_replay(tasks[case],item,options)
        assert count == (accepted if accepted is not None else len(item["calls"]))
        if case=="tau-retail-0":
            assert "1 Test St" in item["steps"][-3]["content"]
        if status == "context_limit":
            assert len(item["steps"][-1]["content"]) > 44000
        print(case, "verified", count, "tool receipts, end state and", errors, "invalid actions")
        assert main(cmd) == 0
    server.shutdown()
