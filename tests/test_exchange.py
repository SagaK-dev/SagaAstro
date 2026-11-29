import json
import tempfile
import unittest
from pathlib import Path

from sagaastro.config import defaults
from sagaastro.store import Store, ConflictError
from sagaastro.exchange import export_profile, import_profile, backup_database, recover_to_new_database
from sagaastro.runtime import inventory

class ExchangeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = Store(self.root/"config.sqlite3")

    def test_roundtrip_and_new_identity(self):
        config = defaults()
        config["site"]["latitude_deg"] = 35
        profile = self.store.create("Wide", config)
        path = self.root/"profile.json"
        export_profile(self.store, profile, path)
        new = import_profile(self.store, path)
        self.assertNotEqual(new, profile)
        self.assertEqual(self.store.get(new)["config"], self.store.get(profile)["config"])
        self.assertEqual(self.store.get(new)["calibration"], "NOT_CALIBRATED")

    def test_refuse_overwrite(self):
        profile = self.store.create("Wide")
        path = self.root/"existing"
        path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            export_profile(self.store, profile, path)
        with self.assertRaises(FileExistsError):
            backup_database(self.store, path)
        self.assertEqual(path.read_bytes(), b"keep")

    def test_reject_duplicate_keys_and_unknown_schema(self):
        path = self.root/"bad.json"
        path.write_text('{"format":"a","format":"b"}')
        with self.assertRaises(ValueError):
            import_profile(self.store, path)
        self.assertEqual(self.store.list(), [])

    def test_backup_recover_to_new_db(self):
        profile = self.store.create("Night")
        cfg = defaults()
        cfg["camera"]["width_px"] = 1920
        self.store.update(profile,cfg,1)
        backup = self.root/"backup.sqlite3"
        target = self.root/"recovered.sqlite3"
        backup_database(self.store,backup)
        recover_to_new_database(backup,target)
        recovered = Store(target)
        self.assertEqual(recovered.get(profile,1)["config"],defaults())
        self.assertEqual(recovered.get(profile)["config"]["camera"]["width_px"],1920)
        with self.assertRaises(FileExistsError):
            recover_to_new_database(backup,target)

    def test_reject_corrupt_backup_without_output(self):
        bad = self.root/"bad.sqlite3"
        bad.write_bytes(b"not sqlite")
        new = self.root/"new.sqlite3"
        import sqlite3
        with self.assertRaises((ValueError,sqlite3.DatabaseError)):
            recover_to_new_database(bad,new)
        self.assertFalse(new.exists())

    def test_draft_resume_and_conflict(self):
        profile = self.store.create("Night")
        cfg = defaults()
        cfg["camera"]["fps"] = 30
        self.store.save_draft(profile,"Night",cfg,3,1)
        reopened = Store(self.store.path)
        self.assertEqual(reopened.load_draft(profile)["step"],3)
        self.assertIsNone(reopened.get(profile)["config"]["camera"]["fps"])
        reopened.update(profile,defaults(),1)
        with self.assertRaises(ConflictError):
            reopened.load_draft(profile)
        reopened.discard_draft(profile)
        self.assertIsNone(reopened.load_draft(profile))

    def test_new_draft_does_not_create_profile(self):
        self.store.save_draft(None,"Night",defaults(),2)
        self.assertEqual(self.store.list(),[])
        self.assertEqual(self.store.load_draft()["name"],"Night")

    def test_restore_appends(self):
        profile = self.store.create("Night")
        cfg = defaults()
        cfg["site"]["latitude_deg"] = 35
        self.store.update(profile,cfg,1)
        self.assertEqual(self.store.restore_revision(profile,1,2),3)
        self.assertEqual(self.store.get(profile)["config"],defaults())
        self.assertEqual(self.store.get(profile,2)["config"]["site"]["latitude_deg"],35)

    def test_inventory_no_claims(self):
        data = inventory(self.root)
        self.assertIsNotNone(data["os"])
        self.assertEqual(data["gpu_acceleration"],"NOT_RUN")
        self.assertIsNone(data["gpu"])
