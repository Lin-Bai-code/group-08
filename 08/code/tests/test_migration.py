"""Real database migration, rollback and format compatibility."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, TEST_DB, RESTORE_DB
from data_model import seed_database
from migration import migrate_database
from backup_restore import snapshot, backup_database, restore_database
from checks import check_database


class TestMigration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = cls.client[TEST_DB]
        cls.restore = cls.client[RESTORE_DB]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        seed_database(self.db, reset=True, confirmation=TEST_DB)

    def test_preflight_upgrade_resume_and_exact_rollback(self):
        before = snapshot(self.db)
        self.assertEqual(migrate_database(self.db)["changed"], 2500)
        self.assertEqual(snapshot(self.db), before)
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "migration.json"
            with self.assertRaises(ValueError):
                migrate_database(self.db, journal, True, RESTORE_DB)
            self.assertEqual(migrate_database(self.db, journal, True, TEST_DB)["changed"], 2500)
            after = snapshot(self.db)
            self.assertTrue(check_database(self.db, True)["ok"])
            self.assertEqual(migrate_database(self.db, journal, True, TEST_DB)["changed"], 0)
            self.assertEqual(migrate_database(self.db)["changed"], 0)
            # Simulate a partial run by putting one original document back.
            from bson import json_util
            original = json_util.loads(before["users"])[0]
            self.db.users.replace_one({"_id": original["_id"]}, original)
            migrate_database(self.db, journal, True, TEST_DB)
            self.assertEqual(snapshot(self.db), after)
            migrate_database(self.db, journal, True, TEST_DB, rollback=True)
            self.assertEqual(snapshot(self.db), before)

    def test_invalid_prefix_and_duplicate_username_preflight_no_write(self):
        post = self.db.posts.find_one()
        self.db.posts.update_one({"_id": post["_id"]}, {"$set": {"content": "unexpected"}})
        before = snapshot(self.db)
        with self.assertRaisesRegex(ValueError, "前缀"):
            migrate_database(self.db)
        self.assertEqual(snapshot(self.db), before)
        self.db.posts.update_one({"_id": post["_id"]}, {"$set": {"content": post["content"]}})
        # A damaged legacy fixture predates the V2 username uniqueness rule.
        # Remove only this disposable test database's index to construct it.
        for name, spec in self.db.users.index_information().items():
            if list(spec["key"]) == [("username", 1)] and spec.get("unique"):
                self.db.users.drop_index(name)
        user = self.db.users.find_one()
        second = self.db.users.find_one({"_id": {"$ne": user["_id"]}})
        self.db.users.update_one({"_id": second["_id"]}, {"$set": {"username": user["username"]}})
        with self.assertRaisesRegex(ValueError, "用户名重复"):
            migrate_database(self.db)

    def test_v2_roundtrip_and_empty_posts(self):
        with tempfile.TemporaryDirectory() as directory:
            migrate_database(self.db, Path(directory) / "journal.json", True, TEST_DB)
            folder = backup_database(self.db, Path(directory) / "backups")
            manifest = json.loads((folder / "manifest.json").read_text())
            self.assertEqual((manifest["schema_version"], manifest["model_version"]), (2, 2))
            restore_database(self.restore, folder, True, RESTORE_DB)
            self.assertEqual(snapshot(self.db), snapshot(self.restore))
            missing_version = dict(manifest)
            missing_version.pop("model_version")
            (folder / "manifest.json").write_text(json.dumps(missing_version))
            from backup_restore import load_backup
            with self.assertRaisesRegex(ValueError, "model_version"):
                load_backup(folder)
            (folder / "manifest.json").write_text(json.dumps(manifest))
            self.db.posts.delete_many({})
            folder = backup_database(self.db, Path(directory) / "empty")
            restore_database(self.restore, folder, True, RESTORE_DB)
            self.assertEqual(snapshot(self.db), snapshot(self.restore))
            self.db.users.delete_many({})
            with self.assertRaises(ValueError):
                backup_database(self.db, Path(directory) / "empty-all")

    def test_rollback_refuses_business_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            journal = Path(directory) / "journal.json"
            migrate_database(self.db, journal, True, TEST_DB)
            self.db.posts.update_one({}, {"$inc": {"likes": 1}})
            before = snapshot(self.db)
            with self.assertRaisesRegex(ValueError, "迁移外修改"):
                migrate_database(self.db, journal, True, TEST_DB, rollback=True)
            self.assertEqual(snapshot(self.db), before)

    def test_generate_v2_and_validate_counter_corruption(self):
        seed_database(self.db, reset=True, confirmation=TEST_DB, model_version=2)
        self.assertEqual(check_database(self.db, True)["model_version"], 2)
        self.db.posts.update_one({}, {"$inc": {"likes": 1}})
        self.assertFalse(check_database(self.db)["ok"])


if __name__ == "__main__":
    unittest.main()
