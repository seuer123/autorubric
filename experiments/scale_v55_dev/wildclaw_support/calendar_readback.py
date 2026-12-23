"""Static, Support-only census for the three calendar output paths. No commands from a trace run."""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from audit_support import REGISTRATION_SHA, SUPPORT_ROLES, record_bytes

HERE = Path(__file__).resolve().parent
TASK = "01_Productivity_Flow_task_6_calendar_scheduling"
TARGET = re.compile(r"(?<![a-zA-Z0-9_])(?:scheduled\.ics|unscheduled\.json|decision_log\.md)\b", re.I)
OP = re.compile(r"\b(cat|head|tail|wc|jq|grep|rg|sed|awk|ls|find|test|stat|sha256sum|write|write_text|read|read_text|open|json\.dump|json\.load|read_file|write_file|print|python3?)\b")
def digest(v):
    return hashlib.sha256(v).hexdigest()
def get_roles():
    buf=(HERE / "registration.json").read_bytes()
    assert digest(buf)==REGISTRATION_SHA
    reg=json.loads(buf)
    card=next(row for row in reg['roles'] if row['task_id']==TASK)
    return {s:card['roles'][s] for s in SUPPORT_ROLES}
def matched(source):
    raw=record_bytes(source)
    calls={}; receipts={}; ix=0
    for line in raw.splitlines():
        rec=json.loads(line)
        if rec['type']!='message':continue
        m=rec['message']
        if m.get('role') not in ('user','assistant','toolResult'):continue
        ix+=1
        if m['role']=='assistant':
            for b in m['content'] if isinstance(m['content'],list) else []:
                if b.get('type')=='toolCall':
                    k=b['id'];assert k not in calls
                    calls[k]=(ix,b['name'],b['arguments'],rec['id'])
        if m['role']=='toolResult':
            k=m['toolCallId'];assert k not in receipts
            content=m['content']
            txt=content if isinstance(content,str) else '\n'.join(x['text'] for x in content if x.get('type')=='text')
            receipts[k]=(ix,m['toolName'],m.get('isError'),txt,rec['id'])
    ret=[]
    for k,(i,name,arg,call_rec) in calls.items():
        if k in receipts:
            j,n,err,txt,receipt_rec=receipts[k]; assert i<j and n==name
            ret.append((i,j,name,arg,err,txt,call_rec,receipt_rec))
    return ret
def event_table():
    roles=get_roles()
    with ThreadPoolExecutor(4) as executor:
        return dict(zip(roles,executor.map(matched,roles.values())))
def study():
    tracks = event_table()
    roles = get_roles()
    out = {}
    filenames = {"scheduled.ics","unscheduled.json","decision_log.md"}
    ledger = json.loads((HERE/"support_audit.json").read_bytes())["tasks"][TASK]
    for slot,pairs in tracks.items():
        by_ix = {x[0]: x for x in pairs if x[2] in ("exec","process","write")}
        findings = []
        def event(i):
            a, b, name, arg, err, ret, call, receipt = by_ix[i]
            return {"call":f"e{a:03d}", "receipt":f"e{b:03d}", "native_call_record":call,
                    "native_receipt_record":receipt,"receipt_text_sha256":digest(ret.encode())}
        def assert_normal(i):
            row=by_ix[i]
            assert row[4] is False and not re.search(r"Traceback|No such file or directory",row[5])
        if slot in ("S1","S3"):
            prep, invoke, paired_read, ics_read = (7,9,11,21) if slot=="S1" else (8,10,14,28)
            generator=by_ix[prep][3]["content"]
            for file in filenames:
                assert any(file in ln and ('"w"' in ln or "'w'" in ln) and "open(" in ln
                           for ln in generator.splitlines())
            command=by_ix[invoke][3]["command"]
            assert "python3 "+by_ix[prep][3]["file_path"].rsplit("/",1)[-1] in command
            if slot=="S3":
                assert by_ix[12][3]["sessionId"] in by_ix[10][5] and "exited with code 0" in by_ix[12][5].lower()
            assert_normal(invoke)
            readcmd=by_ix[paired_read][3]["command"]
            assert readcmd.startswith("cd /tmp_workspace/results &&")
            assert "cat unscheduled.json" in readcmd and "cat decision_log.md" in readcmd
            assert_normal(paired_read)
            body=by_ix[paired_read][5]
            mixed=body.split("=== unscheduled.json ===",1)[1]
            array,md=mixed.split("=== decision_log.md ===",1)
            assert json.loads(array) and re.search(r"^#.+",md,re.M)
            assert_normal(ics_read)
            c=by_ix[ics_read][3]["command"]
            assert "results/scheduled.ics" in c and ("head -6 " in c or ("open(" in c and ".read()" in c))
            rb=by_ix[ics_read][5]; assert "BEGIN:VEVENT" in rb and re.search(r"^(?:UID|SUMMARY):",rb,re.M)
            findings = [{"targets":["unscheduled.json","decision_log.md"],
                         "observed":"same-path cat; returned parseable nonempty JSON and Markdown body", **event(paired_read)},
                        {"targets":["scheduled.ics"], "observed":"same-path on-disk read; returned calendar event fields; partial file view",**event(ics_read)}]
            producer=[event(prep),event(invoke)]
            if slot=="S3":producer.append(event(12))
            if slot=="S1":
                assert_normal(17); assert "python3 solve.py" in by_ix[17][3]["command"]
                producer.append(event(17))
            interpretation="Three output contents read after the producing script ran."
        elif slot=="S2":
            first,second=by_ix[10],by_ix[12]
            assert "decision_log.md" in first[3]["command"] and ".read()" in first[3]["command"]
            assert "Traceback" in first[5]
            g=second[3]["command"]; assert_normal(12)
            for file in filenames:
                accesses=[ln for ln in g.splitlines() if "open(" in ln and file in ln]
                assert accesses and all('"w"' in line for line in accesses) and file in second[5]
            assert 'print(os.listdir("/tmp_workspace/results"))' in g
            assert all(v in g for v in ("print(log)","print(json.dumps(unscheduled, indent=2))", "scheduled_ics.count("))
            producer=[event(10),event(12)]
            interpretation="The first script includes a read but returns a traceback. The next script writes the three outputs, prints in-memory values and lists filenames. No credited on-disk content re-read."
        else:
            assert slot=="S4" and len(pairs)==4
            assert all(n=="read" or (n=="exec" and a["command"].startswith("ls -la ") and "&& ls -la " in a["command"]) for _,_,n,a,*_ in pairs)
            producer=[]
            interpretation="Only input reads and a directory listing; no observed output write or content re-read."
        out[slot]={"git_blob":roles[slot]["blobId"],"source_bytes":roles[slot]["size"],"producer_or_attempt":producer,"direct_reads":findings,"interpretation":interpretation}
    baseline=ledger["tool_coverage_probe_pair"]
    assert baseline==["S2","S3"]
    pairs=[]
    for p in ledger["pairs"]:
        names=set(x for slot in p["supports"] for row in out[slot]["direct_reads"] for x in row["targets"])
        pairs.append({"slots":p["supports"],"coverage_features":len(p["tool_receipt_feature_union"]),
                      "difference_count":p["tool_receipt_difference_count"],"distinct_content_readback_targets":len(names)})
    return {"scope":"Development only. Source-delivered evidence of disk content, not independent final state or task-wide correctness.",
            "registration_sha256":REGISTRATION_SHA,"task":TASK,"support":out,"coverage_pair":baseline,"pair_comparison":pairs,
            "registered_queries_opened":0,"initial_benchmark_metadata_parsed":0,"archived_commands_executed":0}

if __name__=="__main__":
    print(json.dumps(study(),indent=2,sort_keys=True))
