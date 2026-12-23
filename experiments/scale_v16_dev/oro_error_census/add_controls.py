"""Find same-held-model compliant price controls for the three native-budget development tasks."""

from decimal import Decimal
from hashlib import sha256
import json

import duckdb

from scan import CACHE, CAP, HERE, SOURCE, read, sha, stable

# This source-only check binds the numeric match to the final visible budget;
# analyst must review all preceding and subsequent user statements before use.
def qualify(steps):
    user = []
    calls = {}
    receipts = {}
    for step in steps:
        event = step["step_id"]
        if step["source"] == "user":
            user.append((event, step["message"] or ""))
        for c in step["tool_calls"] or []:
            if c["function_name"] == "place_test_order":
                calls[c["tool_call_id"]] = (event, json.loads(c["arguments_json"]))
        for number, x in enumerate(step["observation_results"] or [], 1):
            receipts[x["source_call_id"]] = (event, number, x["content"])
    if len(calls) != 1:
        return None
    (cid, (step, call)), = calls.items()
    if cid not in receipts:
        return None
    receipt_step, number, body = receipts[cid]
    receipt = json.loads(body)
    if not isinstance(receipt, dict) or receipt.get("status") != "placed":
        return None
    row = receipt["order"]
    if row["currency"] != "PHP" or (call["product_id"],call["sku"]) != (row["target"]["product_id"],row["target"]["sku"]):
        return None
    matches = [(n, Decimal(m[1].replace(",","")), text) for n,text in user for m in CAP.finditer(text) if n<step]
    if not matches or Decimal(str(row["price_at_order"])) > matches[-1][1] or not row["in_stock_at_order"]:
        return None
    ref_step,cap,text=matches[-1]
    return {"state":"satisfied","endpoint":"budget","latest_budget_step":ref_step,"call_step":step,"receipt_step":receipt_step,
            "receipt_in_step":number,"budget_php":str(cap),"price_php":str(row["price_at_order"]), "explicit_user_budget":text,
            "later_user_messages":[m for n,m in user if ref_step<n<step and m.strip()]}


def main():
    roles_path = HERE/"recovery_roles.json"
    roles = read(roles_path)
    refs = {}
    files = {x["table"]:x for x in read(SOURCE/"trace_manifest.json")["files"]}
    assets = {table:CACHE/row["path"] for table,row in files.items()}
    assert all(sha(p)==files[table]["sha256"] for table,p in assets.items())
    with duckdb.connect() as db:
        for cell in roles["tasks"]:
            task = cell["task"]
            q = cell["Q"]
            model=q["models_observed"][0]
            untouched_agents={x["agent"] for x in cell["eligible_support_pool"]}
            rows=db.execute("""
                SELECT i.episode_result_id,i.agent_id,i.agent_version_id,i.eval_run_id
                FROM read_parquet(?) i,unnest(i.steps) t(a)
                WHERE i.task_id=? GROUP BY ALL HAVING
                    list(DISTINCT lower(trim(a.model_name))) FILTER (WHERE a.source='agent' AND a.model_name IS NOT NULL)=[?]
            """,[str(assets["inference_trajectories"]),task,model]).fetchall()
            possible=[]
            for episode, agent, version, run in rows:
                if episode==q["episode"] or agent in untouched_agents:
                    continue
                env,=db.execute("SELECT steps FROM read_parquet(?) WHERE task_id=? AND episode_result_id=? AND agent_id=? AND agent_version_id=? AND eval_run_id=?",
                               [str(assets["trajectories"]),task,episode,agent,version,run]).fetchone()
                result=qualify(env)
                if result is not None:
                    possible.append((episode, agent, version, run, result))
            possible.sort(key=lambda x: sha256(("negative-budget-control:"+task+":"+x[0]).encode()).hexdigest())
            print(task, len(possible))
            if possible:
                episode,agent,version,run,result=possible[0]
                refs[task]={"Q_compliant":{"episode":episode,"agent":agent,"agent_version":version,"run_id":run,"models_observed":[model]},
                            "reference":result}
                print(result["budget_php"],result["price_php"],result["explicit_user_budget"],result["later_user_messages"])
    stable(HERE/"control_nominations.json",{"source_scope":"Provisional native price controls from the held-out model; manually review the exact latest field before scoring. Candidate roles do not overlap the admissible Support agent identities.",
                                           "role_sha256":sha(roles_path),"tasks":refs})


if __name__=="__main__":
    main()
