"""Seal the deidentified Support delivery after reconstructing its outcome-blind scope inventory."""
from pathlib import Path
import json
import build
import scope

HERE = Path(__file__).resolve().parent


def main():
    manifest = build.read(HERE / "manifest.json")
    assert build.dump(scope.snapshot()) == (HERE / "scope.json").read_bytes()
    local = [
        "build.py",
        "verify.py",
        "test_public_view.py",
        "scope.py",
        "seal.py",
        "README.md",
        "manifest.json",
        "scope.json",
        "costs.json",
    ]
    local.extend(r["packet"] for r in manifest["rows"] if r["status"] == "ready")
    old = build.BASE.parents[1] / "scale_v52_dev/crm_intake/support_audit"
    fetched = build.h(build.FETCH.read_bytes())
    assert fetched == build.read(old / "delivery.lock.json")["files"]["native.py"]
    lock = {
        "registration_sha256": build.PIN,
        "public_view_sha256": manifest["public_view_sha256"],
        "ready": manifest["ready"],
        "files": {n: build.h((HERE / n).read_bytes()) for n in sorted(local)},
        "source_dependency_sha256": {
            "previous_fetch": fetched,
            "span_scanner": build.h(build.SCANNER.read_bytes()),
        },
    }
    data = (json.dumps(lock, sort_keys=True, indent=2) + "\n").encode()
    build.frozen(HERE / "delivery.lock.json", data)
    print(build.h(data))


if __name__ == "__main__":
    main()
