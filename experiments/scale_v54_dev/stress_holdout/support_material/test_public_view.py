import hashlib, json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from public_view import project


def run():
    rid = "006X0000001AbCdIAK"
    task = 901
    schema = {
        "messages": [
            {
                "role": "system",
                "content": "You are an AI assistant connected to the company's Salesforce CRM through tools.\nToday is 2025-04-15 (Tuesday).\nDO NOT PRINT PRIVATE CONTENT",
            },
            {
                "role": "user",
                "content": "Move the Acme contract to $125K by 2025-07-31 and assign it to Petra Julian.",
            },
            {
                "role": "assistant",
                "content": "I will update the Acme contract.",
                "reasoning_details": ["PRIVATE_REASONING"],
                "tool_calls": [
                    {
                        "id": "secret-id",
                        "function": {
                            "name": "update_record",
                            "arguments": json.dumps(
                                {
                                    "object": "Opportunity",
                                    "id": rid,
                                    "fields": {
                                        "Amount": 125000,
                                        "StageName": "Negotiation/Review",
                                        "CloseDate": "2025-07-31",
                                    },
                                }
                            ),
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": "secret-id",
                "content": json.dumps(
                    {
                        "Id": rid,
                        "Name": "Acme contract",
                        "CloseDate": "2025-07-31T13:17:02.000Z",
                        "success": True,
                        "Email": "petra@example.com",
                        "MobilePhone": "8882225555",
                        "BillingStreet": "205 Bramble Road",
                        "Owner": {"Name": "Petra Julian"},
                    }
                ),
            },
            {
                "role": "assistant",
                "content": "Done. Petra Julian, petra@example.com, 8882225555. Street: 205 Bramble Road.",
            },
        ],
        "final_reply": "Done. Petra Julian, petra@example.com, 8882225555. Street: 205 Bramble Road.",
        "row": {
            "task": task,
            "run": 1,
            "model": "madeup/model",
            "score": "PRIVATE_SCORE",
        },
        "before": "PRIVATE_BEFORE",
        "after": "PRIVATE_AFTER",
    }
    raw = json.dumps(schema).encode()
    loc = {
        "task": task,
        "run": 1,
        "model": "madeup_model",
        "bytes": len(raw),
        "blob": hashlib.sha1(
            b"blob " + str(len(raw)).encode() + b"\x00" + raw
        ).hexdigest(),
    }
    packet, proof = project(task, "S1", raw, loc)
    assert (
        packet["view"]["runtime_date"] == "2025-04-15" and proof["paired_receipts"] == 1
    )
    test = json.dumps(packet)
    for literal in (
        rid,
        "Acme",
        "Petra",
        "Julian",
        "petra@example.com",
        "8882225555",
        "Bramble",
        "secret-id",
        "PRIVATE_",
    ):
        assert literal.lower() not in test.lower(), literal
    for literal in (
        "$125K",
        "2025-07-31T13:17:02.000Z",
        "Negotiation/Review",
        "125000",
    ):
        assert literal in test, literal
    events = packet["view"]["events"]
    assert events[1][2]["calls"][0]["args"]["id"] == events[2][2]["result"]["Id"]
    assert events[1][2]["calls"][0]["id"] == events[2][2]["call_id"] == "e002.c1"
    assert proof["final_reply_matches_last_delivered_assistant"]
    assert (
        packet["objective"] == events[0][2]
        and packet["objective"] == project(task, "Q1", raw, loc)[0]["objective"]
    )
    print("Synthetic source/projection/clock/alias checks passed.")


if __name__ == "__main__":
    run()
