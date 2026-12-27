"""Shared preconditions and public fields, including rejected-write invariants."""
import sys
from pathlib import Path
import unittest
from datetime import datetime
from bson import ObjectId

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from errors import BusinessError
from validators import object_id, coordinates, fields, tags, integer
from presentation import public, public_post
from business import require_v2_database, operator, owned_post
from mongo_config import connect, select_database, TEST_DB
from data_model import seed_database
from backup_restore import snapshot
from app import create_app
from features import add_tag


class TestBusinessFoundation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = select_database(cls.client, TEST_DB)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        seed_database(self.db, reset=True, confirmation=TEST_DB, model_version=2)

    def test_v2_guard_and_operator_ownership(self):
        require_v2_database(self.db)
        post = self.db.posts.find_one()
        actor, found = owned_post(self.db, str(post["_id"]), str(post["author_id"]))
        self.assertEqual(actor["_id"], found["author_id"])
        other = self.db.users.find_one({"_id": {"$ne": actor["_id"]}})
        with self.assertRaises(BusinessError) as error:
            owned_post(self.db, post["_id"], other["_id"])
        self.assertEqual(error.exception.status, 403)
        self.db.users.update_one({"_id": actor["_id"]}, {"$set": {"status": "inactive"}})
        with self.assertRaises(BusinessError):
            operator(self.db, actor["_id"])
        with self.assertRaises(BusinessError) as missing:
            operator(self.db, ObjectId())
        self.assertEqual(missing.exception.status, 404)

    def test_guard_rejects_mixed_model_and_legacy_tag_write(self):
        post = self.db.posts.find_one()
        before = snapshot(self.db)
        with self.assertRaises(BusinessError) as error:
            add_tag(self.db, post["_id"], "新标签")
        self.assertEqual(error.exception.status, 409)
        self.assertEqual(snapshot(self.db), before)
        self.db.users.update_one({}, {"$unset": {"schema_version": ""}})
        with self.assertRaises(BusinessError):
            require_v2_database(self.db)

    def test_public_projection_blocks_future_private_fields(self):
        self.db.users.update_many({}, {"$set": {"phone": "secret", "password": "hidden", "extra": "private"}})
        rows = create_app(self.db).test_client().get("/api/nearby").json
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(not {"phone", "password", "extra"} & row.keys() for row in rows))
        self.assertNotIn("liked_by", public_post({"likes": 2, "liked_by": [ObjectId()]}))

    def test_invalid_input_and_json_errors(self):
        for value in (None, [], 12, "bad"):
            with self.assertRaises(BusinessError):
                object_id(value)
        for xy in ((True, 1), ("nan", 1), (181, 1), (None, 1)):
            with self.assertRaises(BusinessError):
                coordinates(*xy)
        with self.assertRaises(BusinessError):
            fields({"author_id": "x"}, {"body"})
        with self.assertRaises(BusinessError):
            integer(True, "age", 0, 150)
        self.assertEqual(tags([" 美食 ", "美食", "摄影"]), ["美食", "摄影"])
        response = create_app(self.db).test_client().get("/api/nearby?latitude=nan")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["code"], "INVALID_ARGUMENT")

    def test_timestamp_serialization_is_utc(self):
        self.assertEqual(public({"at": datetime(2025, 1, 1)})["at"], "2025-01-01T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
