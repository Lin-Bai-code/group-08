"""User persistence, lifecycle and API tests on an isolated MongoDB instance."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
from bson import ObjectId

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "08/code/backend"))
from mongo_config import connect, select_database, TEST_DB
from backup_restore import snapshot
from errors import BusinessError
from users import create_user, update_user, update_location, set_user_status, get_user, list_users
from app import create_app
from features import nearby_users, search_posts
import users
from indexes import ensure_indexes


class TestUsers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = select_database(cls.client, TEST_DB)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        self.db.posts.delete_many({})
        self.db.users.delete_many({})
        ensure_indexes(self.db)
        self.a = create_user(self.db, {"username": "alice", "longitude": 116.4074,
            "latitude": 39.9042, "age": 22})
        self.b = create_user(self.db, {"username": "bob", "longitude": 116.4074,
            "latitude": 39.9042})
        self.http = create_app(self.db).test_client()

    def test_create_unique_user_and_pagination(self):
        before = snapshot(self.db)
        with self.assertRaises(BusinessError) as caught:
            create_user(self.db, {"username": "alice", "longitude": 0, "latitude": 0})
        self.assertEqual(caught.exception.status, 409)
        self.assertEqual(before, snapshot(self.db))
        page = list_users(self.db, page=2, limit=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["items"][0]["username"], "bob")
        self.assertEqual(list_users(self.db, username="alice")["total"], 1)

    def test_owner_update_and_rejected_fields_do_not_write(self):
        result = self.http.patch(f'/api/users/{self.a["_id"]}', json={
            "operator_id": str(self.a["_id"]), "nickname": "小林", "bio": "摄影"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["nickname"], "小林")
        before = snapshot(self.db)
        for changes in ({"operator_id": str(self.b["_id"]), "age": 20},
                        {"operator_id": str(self.a["_id"]), "followers": 999},
                        {"operator_id": str(self.a["_id"]), "status": "inactive"},
                        {"operator_id": str(self.a["_id"]), "age": True}):
            self.assertIn(self.http.patch(f'/api/users/{self.a["_id"]}', json=changes).status_code,
                          (400, 403))
        self.assertEqual(before, snapshot(self.db))

    def test_location_validation_and_nearby_change(self):
        before = snapshot(self.db)
        for longitude, latitude in ((181, 0), (0, -91), (True, 0), (float("nan"), 0)):
            with self.assertRaises(BusinessError):
                update_location(self.db, self.a["_id"], self.a["_id"], longitude, latitude)
        self.assertEqual(before, snapshot(self.db))
        update_location(self.db, self.a["_id"], self.a["_id"], 0, 0)
        self.assertEqual([r["_id"] for r in nearby_users(self.db)], [self.b["_id"]])

    def test_deactivate_preserves_posts_and_restore(self):
        self.db.posts.insert_one({"schema_version": 2, "author_id": self.a["_id"],
                                  "content": "美食 测试", "tags": ["美食"], "likes": 0})
        before = list(self.db.posts.find())
        row = set_user_status(self.db, self.a["_id"], False)
        self.assertEqual(row["nickname"], "已停用用户")
        self.assertNotIn("location", row)
        self.assertEqual(list_users(self.db)["total"], 1)
        self.assertEqual(len(nearby_users(self.db)), 1)
        self.assertEqual(search_posts(self.db)["total"], 1)
        with self.assertRaises(BusinessError) as caught:
            update_user(self.db, self.a["_id"], self.a["_id"], {"age": 30})
        self.assertEqual(caught.exception.status, 403)
        set_user_status(self.db, self.a["_id"], True)
        self.assertEqual(list_users(self.db)["total"], 2)
        self.assertEqual(list(self.db.posts.find()), before)

    def test_checked_request_can_complete_after_deactivation(self):
        actual = users.operator
        def checked_then_deactivated(db, actor_id):
            actor = actual(db, actor_id)
            set_user_status(db, actor_id, False)
            return actor
        with patch("users.operator", checked_then_deactivated):
            update_user(self.db, self.a["_id"], self.a["_id"], {"age": 33})
        self.assertEqual(self.db.users.find_one({"_id": self.a["_id"]})["age"], 33)
        with self.assertRaises(BusinessError):
            update_user(self.db, self.a["_id"], self.a["_id"], {"age": 34})

    def test_cli_and_http_contract(self):
        result = subprocess.run([sys.executable, str(ROOT / "08/code/backend/06_manage_user.py"),
            "deactivate", str(self.a["_id"]), "--db", TEST_DB, "--confirm-db", TEST_DB],
            env=os.environ.copy(), capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.http.get(f'/api/users/{self.a["_id"]}').json["status"], "inactive")
        self.assertEqual(self.http.get('/api/users/invalid').status_code, 400)
        self.assertEqual(self.http.get(f'/api/users/{ObjectId()}').status_code, 404)
        response = self.http.post('/api/users', json={"username": "carol", "longitude": 0, "latitude": 0})
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("created_at", response.json)

    def test_v1_write_requires_migration(self):
        self.db.users.update_one({"_id": self.b["_id"]}, {"$unset": {"schema_version": ""}})
        before = snapshot(self.db)
        response = self.http.post('/api/users', json={"username": "carol", "longitude": 0, "latitude": 0})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(before, snapshot(self.db))
