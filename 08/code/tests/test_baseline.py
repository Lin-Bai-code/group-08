"""Compatibility baseline for teammate CLIs, read APIs and immutable V1 data."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "08/code/backend"))
from app import create_app
from backup_restore import canonical, load_backup, restore_database, snapshot
from data_model import seed_database
from mongo_config import connect, select_database, TEST_DB, RESTORE_DB


class TestCompatibilityBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = select_database(cls.client, TEST_DB)
        seed_database(cls.db, reset=True, confirmation=TEST_DB)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_teammate_crud_cli_and_aggregation_keep_existing_documents(self):
        existing = self.db.users.insert_one({
            "username": "crud_test", "age": 31, "followers": 17,
            "location": {"type": "Point", "coordinates": [116.4, 39.9]}
        }).inserted_id
        try:
            before = snapshot(self.db)
            result = subprocess.run(
                [sys.executable, str(ROOT / "08/code/backend/03_crud_aggregation.py")],
                cwd=ROOT,
                env=dict(os.environ, MONGODB_DB=TEST_DB, PYTHONIOENCODING="utf-8"),
                capture_output=True, text=True, encoding="utf-8", timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for label in ("[Create]", "[Read]", "[Update]", "[Delete]", TEST_DB):
                self.assertIn(label, result.stdout)
            counts = [int(n) for n in re.findall(r"TOP\d+\s+用户 .*?：发帖 (\d+) 条", result.stdout)]
            expected = sorted(
                [row["count"] for row in self.db.posts.aggregate([
                    {"$group": {"_id": "$author_id", "count": {"$sum": 1}}}
                ])], reverse=True
            )[:5]
            self.assertEqual(counts, expected)
            likes = [int(n) for n in re.findall(r"点赞 (\d+)\s+用户", result.stdout)]
            self.assertEqual(likes, sorted(
                (p["likes"] for p in self.db.posts.find({"likes": {"$gt": 500}})),
                reverse=True
            )[:5])
            self.assertEqual(snapshot(self.db), before)
        finally:
            self.db.users.delete_one({"_id": existing})

    def test_read_api_defaults_and_empty_search_are_read_only(self):
        before = snapshot(self.db)
        browser = create_app(self.db).test_client()
        self.assertEqual(browser.get("/").json["frontend_issue"], 4)
        self.assertEqual(browser.get("/health").json, {"database": TEST_DB, "ok": True})
        rows = browser.get("/api/nearby").json
        self.assertEqual(len(rows), 10)
        self.assertEqual([r["distance_m"] for r in rows], sorted(r["distance_m"] for r in rows))
        self.assertTrue(all(r["distance_m"] <= 5000 for r in rows))
        result = browser.get("/api/posts/search").json
        self.assertEqual(result["total"], 650)
        self.assertEqual(len(result["items"]), 10)
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{24}", p["author_id"]) for p in result["items"]))
        self.assertEqual(browser.get("/api/posts/search?q=missing_baseline_token_xyz").json,
                         {"total": 0, "items": []})
        self.assertEqual(snapshot(self.db), before)

    def test_v1_backup_bytes_and_exact_restore(self):
        folder = ROOT / "08/data/backup/20261226T104244-4e14a1"
        # Pin the delivered bytes independently of the editable manifest.
        expected_hashes = {
            "users.json": "7381959791ef38a131749b7080e4a3daab511d08f668715f2ead6710688ca553",
            "posts.json": "7181b18c0d44299d0ac458a2b6a38e88105514caebe2cd0cef53d96da2a87c5f",
        }
        for name, digest in expected_hashes.items():
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), digest)
        data = load_backup(folder, expected_source="SocialAppDB")
        restored = select_database(self.client, RESTORE_DB)
        restore_database(restored, folder, True, RESTORE_DB)
        self.assertEqual(snapshot(restored), {
            col: canonical(sorted(rows, key=lambda row: row["_id"]))
            for col, rows in data.items()
        })


if __name__ == "__main__":
    unittest.main()
