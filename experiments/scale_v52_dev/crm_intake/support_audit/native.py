"""Read only public message/final fields of explicitly assigned Support objects."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from urllib.request import Request, urlopen
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[2]
sys.path.insert(0, str(EXP / "scale_v2_dev/source_expansion"))
from project_json import Document


def sha(value):
    return hashlib.sha256(value).hexdigest()


def decode(doc, span):
    return json.loads(doc.raw[slice(*span)])


def fetch(repo, revision, loc):
    request = Request(
        "https://raw.githubusercontent.com/"
        + repo
        + "/"
        + revision
        + "/"
        + quote(loc["path"], safe="/"),
        headers={"User-Agent": "passive-public-source-audit"},
    )
    with urlopen(request, timeout=25) as response:
        raw = response.read(loc["bytes"] + 1)
    assert (
        len(raw) == loc["bytes"]
        and hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        == loc["blob"]
    )
    return raw


def public_events(raw):
    doc = Document(raw)
    root = doc.fields()
    row = doc.fields(root["row"][0])
    record = {k: doc.scalar(row[k]) for k in ("task", "model", "run")}
    public = []
    for index, span in enumerate(doc.array(root["messages"])):
        fields = doc.fields(span[0])
        actor = doc.scalar(fields["role"])
        if actor not in ("assistant", "tool", "user"):
            continue
        e = {"index": index, "role": actor}
        for key in ("name", "tool_call_id"):
            if key in fields:
                e[key] = doc.scalar(fields[key])
        if "content" in fields:
            span = fields["content"]
            assert doc.raw[span[0]] not in (
                123,
                91,
            ), "Unsupported public content format"
            e["text"] = doc.scalar(span) or ""
        if "tool_calls" in fields:
            e["calls"] = []
            for cs in doc.array(fields["tool_calls"]):
                c = doc.fields(cs[0])
                f = doc.fields(c["function"][0])
                e["calls"].append(
                    {
                        "binding": doc.scalar(c["id"]),
                        "name": doc.scalar(f["name"]),
                        "arguments": json.loads(doc.scalar(f["arguments"])),
                    }
                )
        public.append(e)
    # No state snapshots, scores, external scripts, runtime reasoning, or notes are decoded.
    final = doc.scalar(root["final_reply"]) if "final_reply" in root else None
    return record, public, final


def referenced_prompt(raw, lineno):
    """First four args on one registered Task constructor. Never visit optional turn scripts."""
    from io import StringIO
    import ast, tokenize

    arg = []
    result = []
    opened = False
    depth = 0
    for t in tokenize.generate_tokens(
        StringIO(
            b"".join(raw.splitlines(keepends=True)[lineno - 1 :]).decode()
        ).readline
    ):
        if not opened:
            if t.string == "(":
                opened = True
            continue
        if t.string in ("(", "[", "{"):
            depth += 1
        if t.string in (")", "]", "}"):
            depth -= 1
        if t.string == "," and depth == 0:
            result.append(arg)
            arg = []
            if len(result) == 4:
                break
        elif t.type in (tokenize.STRING, tokenize.NUMBER):
            arg.append(ast.literal_eval(t.string))
        elif t.type == tokenize.NAME:
            arg.append(("symbol", t.string))
    return result
