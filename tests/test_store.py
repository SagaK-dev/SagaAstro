import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from sagaastro.config import defaults
from sagaastro.store import Store, ConflictError

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/"config.sqlite3"
        self.store = Store(self.path)

    def test_persist_and_reopen(self):
        profile = self.store.create("Night")
        self.assertEqual(Store(self.path).get(profile)["config"], defaults())

    def test_immutable_revision_and_conflict(self):
        profile = self.store.create("Night")
        changed = defaults()
        changed["site"]["latitude_deg"] = 35.0
        self.assertEqual(self.store.update(profile, changed, 1), 2)
        self.assertIsNone(self.store.get(profile,1)["config"]["site"]["latitude_deg"])
        self.assertEqual(self.store.get(profile)["config"]["site"]["latitude_deg"],35.0)
        with self.assertRaises(ConflictError):
            self.store.update(profile, defaults(), 1)
        self.assertEqual(len(self.store.history(profile)), 2)

    def test_invalid_update_is_not_committed(self):
        profile = self.store.create("Night")
        changed = defaults()
        changed["site"]["longitude_deg"] = 181
        with self.assertRaises(ValueError):
            self.store.update(profile, changed, 1)
        self.assertEqual(len(self.store.history(profile)), 1)

    def test_duplicate_rename_archive(self):
        profile = self.store.create("Night")
        other = self.store.duplicate(profile, "Wide")
        self.assertNotEqual(profile, other)
        self.assertEqual(self.store.get(other)["config"], self.store.get(profile)["config"])
        self.store.rename(other, "Wide2")
        self.store.archive(profile)
        self.assertEqual([p["name"] for p in self.store.list()], ["Wide2"])
        self.assertEqual(self.store.get(profile,1)["revision"], 1)
        with self.assertRaises(KeyError):
            self.store.update(profile, defaults(), 1)

    def test_unknown_schema_rejected(self):
        with closing(sqlite3.connect(self.path)) as db:
            with db:
                db.execute("PRAGMA user_version=99")
        # On Windows, this rename also proves the connection released its handle.
        moved = self.path.with_suffix(".moved")
        self.path.rename(moved)
        moved.rename(self.path)
        with self.assertRaises(ValueError):
            Store(self.path)
