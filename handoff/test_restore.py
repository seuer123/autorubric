"""Offline checks for a clean checkout and for existing user data."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import restore
else:
    import restore


PREFIX = "experiments/astra_v3_20261220/private/post/responses/"


class HandoffTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name).resolve()
        self.enterContext(patch.object(restore, "ROOT", self.root))

    def test_manuscript_examples_do_not_require_restored_data(self):
        batches = {"coding02": "c5f84576", "web06": "47940201"}
        names = {f"{PREFIX}{stage}/{batch}.json": case for batch, case in batches.items()
                 for stage in ("fresh", "masked", "FT")}
        records = restore.read_response_records(names)
        self.assertEqual(set(records), set(names))
        for name, case in names.items():
            self.assertIn(case, records[name]["data"])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_edited_response_cannot_be_silently_replaced(self):
        key = PREFIX + "fresh/coding02.json"
        index = restore.read(restore.ARCHIVES / "evidence.files.json")
        edited = b" " * index[key]["bytes"]
        file = self.root / key
        file.parent.mkdir(parents=True)
        file.write_bytes(edited)
        with self.assertRaisesRegex(ValueError, "Response mismatch"):
            restore.read_response_records([key])
        self.assertEqual(file.read_bytes(), edited)

    def test_unlisted_records_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unknown response"):
            restore.read_response_records([PREFIX + "../unknown.json"])

    def test_volume_integrity_is_checked_even_if_length_matches(self):
        part = self.root / "evidence" / "test.part"
        part.parent.mkdir()
        part.write_bytes(b"test")
        checksum = hashlib.sha256(b"data").hexdigest()
        data = {"size": 4, "sha256": checksum,
                "parts": [{"path": "evidence/test.part", "size": 4, "sha256": checksum}]}
        with patch.object(restore, "ARCHIVES", self.root):
            with self.assertRaisesRegex(ValueError, "Bad part"):
                restore.verify_parts("evidence", data)

    def test_conflicting_restore_keeps_original(self):
        source, destination = self.root / "input", self.root / "result"
        source.write_bytes(b"archive")
        destination.write_bytes(b"local edits")
        with self.assertRaisesRegex(ValueError, "Conflict"):
            restore.place(source, destination, restore.digest(source))
        self.assertEqual(destination.read_bytes(), b"local edits")


if __name__ == "__main__":
    unittest.main()
