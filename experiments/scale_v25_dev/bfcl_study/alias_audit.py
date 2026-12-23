"""Flag formatted birth-date mentions with no join to a verification argument alias."""

from hashlib import sha256
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BATCH = HERE.parent / "bfcl_batch" / "v2"
MONTHS = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
    r"Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)
DATE = re.compile(rf"\b(?:{MONTHS})\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+(?:19|20)\d{{2}}\b", re.I)
BIRTH_TERMS = re.compile(r"\bbirth\b|\bborn\b", re.I)


def is_unlinked_birth_date(user_text, argument):
    if not isinstance(argument, str) or not argument or argument in user_text:
        return False
    return any(BIRTH_TERMS.search(user_text[max(0, match.start() - 36):match.end() + 12])
               for match in DATE.finditer(user_text))


def audit():
    roster = json.loads((BATCH / "roster.json").read_bytes())["new_reference_order"]
    selected = json.loads((HERE / "selection.json").read_bytes())
    inputs = {}
    flagged = []
    for t in roster:
        path = BATCH / "query" / f"{t}.json"
        raw = path.read_bytes()
        inputs[t] = sha256(raw).hexdigest()
        user = None
        for event in json.loads(raw)["events"]:
            if event["kind"] == "user":
                user = event
            elif (event["kind"] == "call" and event["operation"] == "verify_traveler_information"
                  and user and is_unlinked_birth_date(user["text"], (event["args"] or {}).get("date_of_birth"))):
                flagged.append({"task": t, "scored": t in selected, "user_event": user["id"],
                                "verification_event": event["id"]})
    return {"checked_new_queries": len(roster), "flagged": flagged, "query_sha256": inputs,
            "scope": "Detects English month-name dates near birth language without the same argument alias in the applicable user turn. Does not compare the original values, certify all redactions, or alter frozen results. No private payload is recorded."}


if __name__ == "__main__":
    report = HERE / "alias_audit.json"
    body = (json.dumps(audit(), ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    if report.exists():
        assert body == report.read_bytes()
    else:
        report.write_bytes(body)
    payload = json.loads(body)
    print(payload["checked_new_queries"], "new Queries checked; flagged binding:", payload["flagged"])
