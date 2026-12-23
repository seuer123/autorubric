"""Recompute the comparison locally from sealed predictions, receipts and projections."""
from pathlib import Path
from conclude import main, verify_lock
from plan import HERE, read


def verify():
    for name in ("registration.lock.json", "reference.lock.json", "delivery.lock.json"):
        verify_lock(HERE, name)
    before = (HERE / "results.json").read_bytes()
    main()
    assert (HERE / "results.json").read_bytes() == before
    results = read(HERE / "results.json")
    assert len(results["rows"]) == 4
    assert len(results["actual_model_attempts"]) == 4
    assert all(row["status"] == "ok" for row in results["actual_model_attempts"])
    print("OK: all stage locks, four model receipts, patch and stdout binding, four endpoint rows.")


if __name__ == "__main__":
    verify()
