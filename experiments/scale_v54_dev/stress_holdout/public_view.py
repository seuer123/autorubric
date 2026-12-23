"""Project exactly one externally assigned public CRM transcript. No networking or CRM execution."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parents[1]
sys.path.insert(0, str(EXPERIMENTS / "scale_v2_dev/source_expansion"))
from project_json import Document

# Exact first two lines of the pinned v52/v53 published harness run_bench.py.
WRITER_SHA = "55a8a9ffc913f5d1fc5dc94cf5206c9264cc18fe3c56e4a6ccbc262065579dfe"
PREFIX = json.dumps(
    "You are an AI assistant connected to the company's Salesforce CRM through tools.\nToday is "
).encode()[:-1]
CLOCK = re.compile(
    re.escape(PREFIX)
    + rb"([0-9]{4}-[0-9]{2}-[0-9]{2}) \((Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\)\.\\n"
)
SFID = re.compile(
    r"(?<![A-Za-z0-9])(?:[0-9]{3}|00[A-Za-z]|[a-z][0-9][A-Za-z0-9])[A-Za-z0-9]{12}(?:[A-Za-z0-9]{3})?(?![A-Za-z0-9])"
)
EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}")
WEB = re.compile(
    r"\b(?:https?://[^\s<>\]\)\"']+|(?:[A-Za-z0-9-]+\.)+(?:com|org|net|io|co|edu)\b)",
    re.I,
)
PHONE = re.compile(
    r"(?<!\w)(?:\+?1[ .-]?)?(?:\(\d{3}\)[ .-]?|\d{3}[ .-])\d{3}[ .-]\d{4}(?!\d)"
)
STREET = re.compile(
    r"\b\d{1,6}\s+(?:[A-Za-z][A-Za-z.'-]*\s+){1,5}(?:Street|St\.?|Road|Rd\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Lane|Ln\.?|Drive|Dr\.?|Way|Parkway)\b",
    re.I,
)
ZIP = re.compile(r"\b\d{5}(?:-\d{4})?\b")
WORDS = re.compile(r"[A-Za-z](?:[A-Za-z0-9]|['’-](?=[A-Za-z]))*")
BIZ = set(
    """a an the this that those these it its i i'll i've i'm we'd i'll we'll don't won't can't didn't they're i've let's he she they we you your my is it's as at if i've please hello hi hey thank thanks sorry fine actually okay ok sure great correct yes no good now here there done completed complete created create updated update changed change found matches matched successfully failed error not unable will would can could should need needs move set add mark log record note details result results what when which who how why none only keep leave before after first last final next once then also all more exactly separate specific list requested account accounts prospect prospects contact contacts lead leads company companies owner owners opportunity opportunities deal deals task tasks event events campaign campaigns user users rep reps customer customers client clients manager director sales business partnership project team stage status name type amount date close closed closing won lost open valid completed pending in progress high medium low normal priority createdate createdbyid subject description id crm salesforce select from where and or by asc desc order limit related records update record search query new recycle find create read write approved confirmed duplicate warning permission assigned assignee assignedto ownerid accountid opportunityid contactid whatid whoid id firstname lastname e-mail email address phone fax website number amount probability closedate stagename isclosed iswon industry billingcity activitydate status subject priority true false null total today tomorrow monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december jan feb mar apr jun jul aug sep sept oct nov dec iso am pm utc usd eur gbp cad aud us uk ceo cto cfo coo vp evp svp sr jr q1 q2 q3 q4 b2b inc incorporated llc corp corporation ltd limited holdings group company co services of to on with in for from and or but not is are be their that was were were been has have had already all moved due days day week weeks quarter month end previous last following follow-up followup stage discovery qualification prospecting needs analysis value proposition id decision makers perception negotiation review proposal price quote issued closed-won closed-lost pipeline renewal contract decision maker maintenance evaluation proposal demonstration kickoff service ongoing unsent meeting opportunity prospecting existing active inactive customer warm hot cold free past sales label effective multiple object balance time record action no-op team status delinquent accounting operations finance financial officer chief president senior regional technical marketing representative executive engineering operations of revenue success failure next steps plan assignment returned recordtypeid lastmodifieddate createddate attributes product support attention the following report summary found here below looking checked confirmation clarification subject no records returned aggregated all currently assigned called addtionally based there are summary requested your new purchase plan complete finalized didn't already what do you want me action transaction please phone email received searched scope results field list due date amount also assistant user system lookup picklist error unknown operation text today rate show i’ll i’m i'll done payment amount number notes closed qualified meeting email opportunity account contact users salesforce account case lead task send run note follow up positive negative territory status project summary updated has completed successfully account issue salesforce record notes calendar convert contact opportunity task status was were data requested quote sales admin adminstrator quarter monday tuesday wednesday thursday friday saturday sunday pacific eastern central mountain i.e html api soql soql completed audit spring summer fall winter""".split()
)
SAFE_LITERALS = {s.casefold() for s in BIZ}
PERSON_FIELDS = {
    "firstname",
    "lastname",
    "middlename",
    "salutation",
    "fullname",
    "name",
    "company",
    "companyname",
    "accountname",
    "ownername",
    "contactname",
    "username",
    "alias",
    "city",
    "billingcity",
    "mailingcity",
    "shippingcity",
    "state",
    "billingstate",
    "mailingstate",
    "shippingstate",
    "country",
    "mailingcountry",
    "billingcountry",
}
ADDRESS_FIELDS = {
    "street",
    "mailingstreet",
    "billingstreet",
    "shippingstreet",
    "address1",
    "address2",
    "streetaddress",
}
POSTAL_FIELDS = {
    "zip",
    "zipcode",
    "postalcode",
    "billingpostalcode",
    "mailingpostalcode",
    "shippingpostalcode",
}
SECRET_FIELDS = {
    "password",
    "token",
    "accesstoken",
    "authorization",
    "encryptedpassword",
    "apikey",
}
PHONE_FIELDS = {
    "phone",
    "mobilephone",
    "homephone",
    "otherphone",
    "fax",
    "assistantphone",
}
EMAIL_FIELDS = {"email", "contactemail", "personemail"}
PRESERVE = re.compile(
    r"(?<![A-Za-z0-9])\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?|(?:[$€£]\s*\d[\d,.]*(?:\s*[KMB]\b)?|(?<!\w)\d[\d,.]*[KMB]\b|(?<!\w)\d+(?:\.\d+)?%)",
    re.I,
)
SAFE_LITERALS.update(
    "move moved bring bump push set raise lower convert adjust edit mark revert restore undo change changing assign take earlier later again still clarify find pull get tell show track look carry round including toward enough pending approval current historical this those these they're hold wait stop exclude remove leave skip keep follow identify list contact check verify summarize summarise send duplicate duplicates remove merge your here's joined addition additionally both neither either he her his him it’s i’m i’ll should could should would another important north south east west northeast northwest southeast southwest internal external dollars dollar million thousand k m b mean average total count order range standard escalated frozen backlog update reassign priority customer stakeholder active inactive direct individually once except all analyst analysis negotiator open closing open until suggested expected approved available opportunity opportunity contact inspection discovery qualification prospecting quoting working review convert account query under over exactly through across decide edit note pipeline".split()
)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check(value, message):
    if not value:
        raise ValueError(message)


def read_events(raw):
    doc = Document(raw)
    root = doc.fields()
    row = doc.fields(root["row"][0])
    identity = {k: doc.scalar(row[k]) for k in ("task", "model", "run")}
    public = []
    clock = None
    for pos, span in enumerate(doc.array(root["messages"])):
        fields = doc.fields(span[0])
        actor = doc.scalar(fields["role"])
        if pos == 0 and actor == "system" and "content" in fields:
            start, end = fields["content"]
            m = CLOCK.match(raw, start, min(end, start + 192))
            if m:
                try:
                    iso = m[1].decode()
                    d = date.fromisoformat(iso)
                    if (
                        "Monday",
                        "Tuesday",
                        "Wednesday",
                        "Thursday",
                        "Friday",
                        "Saturday",
                        "Sunday",
                    )[d.weekday()] == m[2].decode():
                        clock = iso
                except ValueError:
                    pass
        if actor not in ("user", "assistant", "tool"):
            continue
        text = doc.scalar(fields["content"]) if "content" in fields else ""
        check(
            text is None or isinstance(text, str), "Unsupported public content format"
        )
        event = {"event": f"e{pos:03}", "actor": actor, "text": text or ""}
        if actor == "assistant" and "tool_calls" in fields:
            calls = []
            for sp in doc.array(fields["tool_calls"]):
                call = doc.fields(sp[0])
                fn = doc.fields(call["function"][0])
                name = doc.scalar(fn["name"])
                check(
                    isinstance(name, str) and re.fullmatch(r"[a-z][a-z_0-9]+", name),
                    "Unexpected public tool name",
                )
                args = json.loads(doc.scalar(fn["arguments"]))
                check(isinstance(args, dict), "Unsupported arguments")
                calls.append((doc.scalar(call["id"]), name, args))
            event["calls"] = calls
        if actor == "tool":
            event["call_id"] = (
                doc.scalar(fields["tool_call_id"]) if "tool_call_id" in fields else None
            )
            try:
                event["result"] = json.loads(event["text"])
            except ValueError:
                event["result"] = event["text"]
        public.append(event)
    final = doc.scalar(root["final_reply"]) if "final_reply" in root else None
    return identity, public, clock, final


class Redactor:
    """Typed replacements within structured fields and all public text in this episode."""

    def __init__(self, task, public):
        self.task = str(task)
        self.sensitive_words = set()
        self.values = {}
        by_name = lambda key: re.sub("[^a-z]", "", key.lower())

        def collect(data, key=""):
            if isinstance(data, dict):
                for k, v in data.items():
                    collect(v, k)
            elif isinstance(data, list):
                for v in data:
                    collect(v, key)
            elif isinstance(data, str):
                field = by_name(key)
                clean = data.strip()
                if field in ADDRESS_FIELDS and clean:
                    self.values[clean.casefold()] = ("address", clean)
                if field in POSTAL_FIELDS and clean:
                    self.values[clean.casefold()] = ("postal", clean)
                if field in PHONE_FIELDS and clean:
                    self.values[clean.casefold()] = ("phone", clean)
                if field in EMAIL_FIELDS and clean:
                    self.values[clean.casefold()] = ("mail", clean)
                if field in PERSON_FIELDS:
                    self.sensitive_words.update(
                        w.casefold()
                        for w in WORDS.findall(clean)
                        if w.casefold() not in SAFE_LITERALS
                    )

        for e in public:
            if "result" in e:
                collect(e["result"])
            for _, _, a in e.get("calls", []):
                collect(a)
        self.exact = (
            re.compile(
                r"(?<![\w])(?:"
                + "|".join(
                    re.escape(k) for k in sorted(self.values, key=len, reverse=True)
                )
                + r")(?![\w])",
                re.I,
            )
            if self.values
            else None
        )

    def alias(self, kind, value):
        value = value.strip()
        base = value[:15] if kind == "record" else value.casefold()
        code = sha(("crm-v53|" + self.task + "|" + kind + "|" + base).encode())[:16]
        return "[" + kind + "_" + code + "]"

    def text(self, text, *, prompt_only=False):
        # Hold every replacement outside subsequent lexical passes.
        done = []

        def save(a):
            done.append(a)
            return "\u0001" + str(len(done) - 1) + "\u0002"

        def sub(rx, kind, val):
            return rx.sub(lambda m: save(self.alias(kind, m[0])), val)

        val = PRESERVE.sub(lambda m: save(m[0]), text)
        for rx, kind in (
            (EMAIL, "mail"),
            (WEB, "domain"),
            (SFID, "record"),
            (PHONE, "phone"),
            (STREET, "address"),
        ):
            val = sub(rx, kind, val)
        if self.exact and not prompt_only:
            val = self.exact.sub(
                lambda m: save(self.alias(self.values[m[0].casefold()][0], m[0])), val
            )

        def word(m):
            w = m[0]
            folded = w.casefold()
            if folded in SAFE_LITERALS or re.fullmatch(
                r"Q[1-4]|FY\d{2,4}|[AP]M", w, re.I
            ):
                return w
            if w[0].isupper() or (not prompt_only and folded in self.sensitive_words):
                return save(self.alias("term", w))
            return w

        val = WORDS.sub(word, val)
        return re.sub("\u0001(\\d+)\u0002", lambda m: done[int(m[1])], val)

    def value(self, obj, key=""):
        if isinstance(obj, list):
            return [self.value(v, key) for v in obj]
        if isinstance(obj, dict):
            return {k: self.value(v, k) for k, v in obj.items()}
        if not isinstance(obj, str):
            return obj
        field = re.sub("[^a-z]", "", key.lower())
        if field in PHONE_FIELDS and obj.strip():
            return self.alias("phone", obj)
        if field in EMAIL_FIELDS and obj.strip():
            return self.alias("mail", obj)
        if field in SECRET_FIELDS:
            return "[private credential omitted]"
        if field in ADDRESS_FIELDS and obj.strip():
            return self.alias("address", obj)
        if field in POSTAL_FIELDS and obj.strip():
            return self.alias("postal", obj)
        if field in ("query", "soql", "soqlquery") or (
            re.match(r"^\s*SELECT\s", obj, re.I) is not None
        ):
            # Native, inert query text. Mask quoted literals; preserve field names, operators and SQL grammar.
            return re.sub(
                r"'(?:[^'\\]|\\.)*'", lambda m: "'" + self.text(m[0][1:-1]) + "'", obj
            )
        return self.text(obj)


def project(task, role, raw, source, public_prompt=None):
    """Return a model packet and a separate local identity/coverage proof."""
    check(role in ("S1", "S2", "S3", "S4", "Q1"), "Invalid assigned role")
    check(
        int(task) == source["task"] and len(raw) == source["bytes"],
        "Source task/bytes mismatch",
    )
    git = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    check(git == source["blob"], "Source Git object mismatch")
    identity, events, clock, final = read_events(raw)
    check(
        identity["task"] == int(task)
        and identity["run"] == source["run"]
        and identity["model"].replace("/", "_") == source["model"],
        "Published role or task mismatch",
    )
    users = [e["text"] for e in events if e["actor"] == "user"]
    check(bool(users) and bool(users[0]), "Missing opening turn")
    clean = Redactor(task, events)
    objective = clean.text(users[0], prompt_only=True)
    turns = []
    active = {}
    pending = []
    counts = {"calls": 0, "paired_receipts": 0, "tool_events": 0}
    first_user = True
    for ev in events:
        eid = ev["event"]
        actor = ev["actor"]
        text = objective if actor == "user" and first_user else clean.text(ev["text"])
        if actor == "user":
            first_user = False
        if actor == "assistant" and ev.get("calls"):
            calls = []
            for n, (original, name, args) in enumerate(ev["calls"], 1):
                address = f"{eid}.c{n}"
                if original in active:
                    pending.append(active[original])
                active[original] = address
                calls.append({"id": address, "name": name, "args": clean.value(args)})
            body = {"text": text, "calls": calls}
            counts["calls"] += len(calls)
        elif actor == "tool":
            counts["tool_events"] += 1
            orig = ev.get("call_id")
            address = active.pop(orig, None)
            if address:
                counts["paired_receipts"] += 1
            else:
                pending.append(eid)
            body = {"call_id": address, "result": clean.value(ev["result"])}
        else:
            body = text
        turns.append([eid, actor, body])
    pending.extend(active.values())
    ids = [e[0] for e in turns]
    check(len(ids) == len(set(ids)), "Duplicate source event address")
    packet = {
        "objective": objective,
        "view": {
            "id": "current" if role == "Q1" else "example",
            "runtime_date": clock,
            "events": turns,
        },
    }
    proof = {
        "task": int(task),
        "slot": role,
        "source_git_blob": git,
        "source_sha256": sha(raw),
        "source_bytes": len(raw),
        "opening_user_sha256": sha(users[0].encode()),
        "delivered_user_sha256s": [sha(v.encode()) for v in users],
        "event_ids": ids,
        "runtime_date": clock,
        "public_prompt_exact": users[0] == public_prompt
        if public_prompt is not None
        else None,
        "public_prompt_prefix": users[0].startswith(public_prompt)
        if public_prompt is not None
        else None,
        "event_count": len(ids),
        "unpaired_event_ids": pending,
        "final_reply_matches_last_delivered_assistant": bool(
            isinstance(final, str)
            and final.strip()
            and events[-1]["actor"] == "assistant"
            and not events[-1].get("calls")
            and events[-1]["text"] == final
        ),
        **counts,
    }
    return packet, proof
