"""Memory-only public-source replay for the two frozen Git objects."""
from pathlib import Path
import hashlib
import json
import gzip
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
PROTOCOL_SHA = "99a467a00efe155c61f94ba10af6ec1ffa5ce30f6612af69269494283e7d394b"
digest = lambda b: hashlib.sha256(b).hexdigest()

def load():
    config_bytes = (HERE / "reader_protocol.json").read_bytes()
    assert digest(config_bytes) == PROTOCOL_SHA
    rules = json.loads(config_bytes)
    assert list(rules["allowed"]) == ["prompt", "Q1"]
    out, receipts = {}, {}
    for role, loc in rules["allowed"].items():
        uri = "https://raw.githubusercontent.com/{}/{}/{}".format(
            loc["repository"], loc["revision"], urllib.parse.quote(loc["path"], safe="/"))
        with urllib.request.urlopen(uri, timeout=12) as f:
            assert f.geturl() == uri
            raw = f.read(loc["size"] + 1)
        assert len(raw) == loc["size"]
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        assert blob == loc["blob"]
        content = gzip.decompress(raw) if role == "Q1" else raw
        receipts[role] = dict(git_blob=blob, bytes=len(raw), raw_sha256=digest(raw),
                              decoded_sha256=digest(content), decoded_bytes=len(content))
        out[role] = json.loads(content) if role == "Q1" else content.decode()
    return out, receipts
