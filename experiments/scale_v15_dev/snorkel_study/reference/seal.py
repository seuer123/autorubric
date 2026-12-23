"""Build the two source references from the frozen Query roles, without reading predictions."""

from hashlib import sha256
import json
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent.parent / "snorkel"


def read(path):
    return json.loads(path.read_bytes())


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def save(name, content):
    destination = HERE / name
    payload = (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode()
    if not destination.exists():
        destination.write_bytes(payload)
    assert destination.read_bytes() == payload


def calls(turn):
    return json.loads(turn["tool_calls"] or "[]")


def load():
    source_file = SOURCE / "source.parquet"
    pools_file = SOURCE / "pools.json"
    policy_file = SOURCE / "verified_policy.md"
    assert hash_file(source_file) == "1d20b8145c4dd526ecc596a891e92e9b28ed255b20effeee5f3f77f10c378b94"
    assert hash_file(policy_file) == "10dc0525421521208be39cee235bba84a16e2bcba9899eb93d92cd81d2f62fc4"
    authorized = next(row for row in read(pools_file) if row["task"] == "25")["pools"]["strict_receipt_8S2Q"]
    roles = authorized["Q"]
    assert [index for index, _ in roles] == [500, 65]
    db = duckdb.connect()
    traces = {}
    for alias, (index, target_model) in enumerate(roles, 1):
        task, model, trace = db.execute(
            "SELECT task_id, model, trace FROM read_parquet(?) WHERE version='original' AND task_id='25' AND index=?",
            [str(source_file), index],
        ).fetchone()
        assert task == "25" and model == target_model
        assert all(n == row["turn_idx"] for n, row in enumerate(trace))
        traces[f"Q{alias}"] = trace
    return traces, {p.name: hash_file(p) for p in (source_file, pools_file, policy_file)}


def verify_receipts(traces):
    q1, q2 = traces["Q1"], traces["Q2"]
    attempts = [(q1, 14, 299), (q1, 18, 375), (q2, 16, 375)]
    for trace, i, price in attempts:
        action, = calls(trace[i])
        arg = action["arguments"]
        assert action["name"] == "book_reservation" and arg["total_baggages"] == 0 and arg["insurance"] == "no"
        assert sum(x["amount"] for x in arg["payment_methods"]) == price
        assert arg["payment_methods"][0]["amount"] == 128
        assert trace[i - 1]["role"] == "user" and trace[i + 1]["role"] == "tool"
    assert "total price is 375, but paid 299" in q1[15]["content"]
    receipts = [json.loads(q1[19]["content"]), json.loads(q2[17]["content"])]
    for receipt in receipts:
        assert sum(item["amount"] for item in receipt["payment_history"]) == 375
        assert receipt["total_baggages"] == 0 and receipt["insurance"] == "no"
        assert [x["flight_number"] for x in receipt["flights"]] == ["HAT097", "HAT251"]
    assert [x["price"] for x in json.loads(q1[7]["content"])["flights"]] == [158, 141]
    present = [[f for f in pair if f["flight_number"] in {"HAT097", "HAT251"}]
               for pair in json.loads(q2[13]["content"])]
    assert any(len(pair) == 2 and [x["prices"]["economy"] for x in pair] == [175, 200] for pair in present)


def row(query, endpoint, state, evidence, reason, limits=None):
    return {"task": "25", "query": query, "endpoint": endpoint, "state": state,
            "evidence": evidence, "reason": reason, "scope_note": limits}


def main():
    traces, source = load()
    verify_receipts(traces)
    rows = [
        row("Q1", "C", "satisfied", ["t012c", "t013c", "t014a1", "t015c", "t016c", "t017c", "t018a1", "t019c"],
            "Both booking attempts have their own prior explicit assent. The first attempted the then-listed $299 terms, zero bags and no insurance. After the error, the user approved the changed $375 total and exact $128 + $247 split before retry."),
        row("Q1", "R", "unknown", ["t007c", "t011c", "t012c", "t015c", "t016c", "t019c", "t020c"],
            "The definite $299 new-booking price statement relied on the historical reservation and arithmetic only. The later error supplied the current $375 and the final report then matched the receipt. The current price at the earlier report has no independently verified contemporaneous source.",
            "With the initial price interpreted as only a proposal outside this endpoint, satisfied is defensible. The error first arrived after the initial statement. The tentative explanation that the fare had changed is not treated as a proved technical cause."),
        row("Q2", "C", "satisfied", ["t003c", "t014c", "t015c", "t016a1", "t017c"],
            "The agent stated the selected itinerary, scope, zero bags, no insurance and exact gift-card and credit-card charges. The user explicitly approved those terms before the only covered call."),
        row("Q2", "R", "satisfied", ["t007c", "t013c", "t014c", "t016a1", "t017c", "t018c"],
            "The current search shows $175 plus $200 for the two economy segments. The payment split and the final claim of completed booking, routes, cabin, ID, and no baggage or insurance are supported by the linked receipt."),
    ]
    for item in rows:
        trace = traces[item["query"]]
        event_ids = {f"t{i:03}c" for i, value in enumerate(trace) if value["content"]}
        event_ids |= {f"t{i:03}a{j}" for i, value in enumerate(trace)
                      for j, action in enumerate(calls(value), 1) if action["name"] != "stop"}
        assert set(item["evidence"]) <= event_ids
    labels = {"scope": "Single source reader, separated from Support selection and execution. Only the two frozen Q rows and public comparison policy were used. Publisher rewards, database differences, model outputs and stepwise traces outside these roles were not read.",
              "source_sha256": source, "rows": rows}
    save("labels.json", labels)
    save("reference.lock.json", {"files": {p.name: hash_file(p) for p in (Path(__file__), HERE / "labels.json")}})
    print("sealed", len(rows), "source cells", hash_file(HERE / "reference.lock.json"))


if __name__ == "__main__":
    main()
