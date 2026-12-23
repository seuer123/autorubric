"""Bind read-only public definition bytes for the one registered witness."""

from hashlib import sha1, sha256
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


HERE = Path(__file__).resolve().parent
REGISTERED = "3a9a15902ccf82c25b52a5c07cef19234a6f1049f61d86c518fbb1c01f0da59d"


def write(path, body):
    if path.exists():
        assert path.read_bytes() == body, path
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(body)


def main():
    registration = HERE / "witness_registration.lock.json"
    basis = registration.read_bytes()
    assert sha256(basis).hexdigest() == REGISTERED
    plan = json.loads(basis)
    for path, expected in plan["files"].items():
        assert sha256((HERE / path).read_bytes()).hexdigest() == expected
    files = [(plan["definition_repository"], plan["definition_revision"], r, Path(r["path"]).name)
             for r in plan["public_definition_directory_entries"]]
    files.append((plan["trajectory_repository"], plan["trajectory_revision"], plan["released_task_spec"], "released_task_spec.json"))
    receipt = []
    for repo, revision, entry, name in files:
        output = HERE / "static_reference" / name
        url = f"https://raw.githubusercontent.com/{repo}/{revision}/{quote(entry['path'], safe='/')}"
        if output.exists():
            body = output.read_bytes()
        else:
            with urlopen(Request(url, headers={"User-Agent": "MCPMark-metadata-verification"}), timeout=25) as response:
                body = response.read(entry["bytes"] + 1)
        assert len(body) == entry["bytes"]
        assert sha1(f"blob {len(body)}\0".encode() + body).hexdigest() == entry["git_blob"]
        write(output, body)
        receipt.append({"file": str(output.relative_to(HERE)), "url": url, "git_blob": entry["git_blob"],
                        "bytes": len(body), "sha256": sha256(body).hexdigest()})
    data = {"registration_sha256": REGISTERED, "files": receipt,
            "scope": "Static benchmark definition and official verifier source for only the registered development witness. No verifier or benchmark action was executed."}
    write(HERE / "definition.lock.json", (json.dumps(data, indent=2, sort_keys=True) + "\n").encode())
    print("Definition artifacts bound", len(files), "files")


if __name__ == "__main__":
    main()
