"""Real MongoDB lifecycle tests. Never initialize the formal demonstration DB."""
import json
import sys
import tempfile
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, select_database, TEST_DB, RESTORE_DB
from data_model import seed_database
from indexes import ensure_indexes, verify_indexes
from checks import check_database
from backup_restore import import_database, backup_database, restore_database, snapshot, load_backup

class TestDataLifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = select_database(cls.client, TEST_DB)
        cls.restore = select_database(cls.client, RESTORE_DB)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        seed_database(self.db, reset=True, confirmation=TEST_DB)

    def test_baseline_and_repeated_indexes(self):
        ensure_indexes(self.db)
        self.db.posts.create_index("likes")
        ensure_indexes(self.db)
        self.assertTrue(all(verify_indexes(self.db).values()))
        self.assertIn("likes_1", self.db.posts.index_information())
        self.assertTrue(check_database(self.db, baseline=True)["ok"])

    def test_preserved_and_explicit_reset(self):
        before = snapshot(self.db)
        result = seed_database(self.db)
        self.assertEqual(result["status"], "preserved")
        self.assertEqual(before, snapshot(self.db))
        with self.assertRaises(ValueError):
            seed_database(self.db, reset=True, confirmation=RESTORE_DB)
        self.assertEqual(before, snapshot(self.db))
        self.db.posts.delete_one({})
        partial = snapshot(self.db)
        self.assertEqual(seed_database(self.db)["status"], "preserved")
        self.assertEqual(partial, snapshot(self.db))
        self.assertFalse(check_database(self.db, baseline=True)["ok"])

    def test_unknown_database_rejected(self):
        with self.assertRaises(ValueError):
            seed_database(self.client["SocialAppDB_typo"])

    def test_backup_restore_roundtrip_and_protection(self):
        source = snapshot(self.db)
        with tempfile.TemporaryDirectory() as directory:
            folder = backup_database(self.db, directory)
            report = restore_database(self.restore, folder, True, RESTORE_DB)
            self.assertTrue(report["ok"])
            self.assertEqual(source, snapshot(self.restore))
            with self.assertRaises(ValueError):
                restore_database(self.db, folder, True, TEST_DB)
            with self.assertRaises(ValueError):
                restore_database(self.restore, folder)
            self.assertEqual(source, snapshot(self.db))

    def test_corrupt_backup_does_not_change_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = backup_database(self.db, directory)
            restore_database(self.restore, folder, True, RESTORE_DB)
            before = snapshot(self.restore)
            path = folder / "posts.json"
            path.write_bytes(path.read_bytes() + b" ")
            with self.assertRaises(ValueError):
                restore_database(self.restore, folder, True, RESTORE_DB)
            self.assertEqual(before, snapshot(self.restore))

    def test_manifest_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = backup_database(self.db, directory)
            path = folder / "manifest.json"
            metadata = json.loads(path.read_text())
            metadata["collections"]["posts"]["file"] = "../posts.json"
            path.write_text(json.dumps(metadata))
            with self.assertRaises(ValueError):
                load_backup(folder)

    def test_distributed_backup(self):
        folder = Path(__file__).resolve().parents[2] / "data/backup/20261226T104244-4e14a1"
        data = load_backup(folder, expected_source="SocialAppDB")
        self.assertEqual((len(data["users"]), len(data["posts"])), (500, 2000))
        with self.assertRaises(ValueError):
            import_database(self.db, folder)

    def test_import_rejects_nonempty_formal_database(self):
        from unittest.mock import Mock
        folder = Path(__file__).resolve().parents[2] / "data/backup/20261226T104244-4e14a1"
        for occupied in ("users", "posts"):
            class Target(dict):
                name = "SocialAppDB"
            db = Target(users=Mock(), posts=Mock())
            for name, collection in db.items():
                collection.find_one.return_value = {"_id": 1} if name == occupied else None
            with self.assertRaisesRegex(ValueError, "正式库已有数据"):
                import_database(db, folder)
            for collection in db.values():
                collection.delete_many.assert_not_called()
                collection.insert_many.assert_not_called()
