"""Real MongoDB conditional likes, concurrency and backup regression."""
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, select_database, TEST_DB, RESTORE_DB
from indexes import ensure_indexes
from users import create_user, set_user_status
from posts import create_post, set_liked, update_post
from errors import BusinessError
from app import create_app
from backup_restore import backup_database, restore_database, snapshot
from checks import check_database
from bson import ObjectId


class TestLikes(unittest.TestCase):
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
        self.ids = [create_user(self.db, {"username": "like_" + str(i),
                    "longitude": 116.4, "latitude": 39.9})["_id"] for i in range(11)]
        self.post = create_post(self.db, self.ids[0], {"body": "正文", "tags": ["美食"]})
        self.ident = self.post["_id"]

    def test_idempotent_cycle_and_historical_base(self):
        self.db.posts.update_one({"_id": self.ident}, {"$set": {"base_likes": 128, "likes": 128}})
        expected = [(True, 129, 1), (True, 129, 0), (False, 128, 1), (False, 128, 0)]
        for liked, total, modified in expected:
            result = set_liked(self.db, self.ident, self.ids[1], liked)
            self.assertEqual((result["likes"], result["modified"], result["liked"]),
                             (total, modified, liked))
            self.assertNotIn("liked_by", result)
        row = self.db.posts.find_one({"_id": self.ident})
        self.assertEqual((row["revision"], row["base_likes"]), (0, 128))

    def _parallel(self, actors, liked):
        barrier = Barrier(len(actors))
        def call(actor):
            barrier.wait(timeout=15)
            return set_liked(self.db, self.ident, actor, liked)
        with ThreadPoolExecutor(max_workers=len(actors)) as pool:
            return list(pool.map(call, actors))

    def test_same_user_concurrent_requests_change_once(self):
        for liked, total in ((True, 1), (False, 0)):
            results = self._parallel([self.ids[1]] * 10, liked)
            self.assertEqual(sum(r["modified"] for r in results), 1)
            row = self.db.posts.find_one({"_id": self.ident})
            self.assertEqual((row["likes"], len(row["liked_by"])), (total, total))

    def test_distinct_users_and_content_edit_do_not_lose_writes(self):
        actors = self.ids[1:]
        results = self._parallel(actors, True)
        self.assertEqual(sum(r["modified"] for r in results), 10)
        barrier = Barrier(2)
        def edit():
            barrier.wait(timeout=15)
            return update_post(self.db, self.ident, self.ids[0], {"body": "修改正文"}, 0)
        def unlike():
            barrier.wait(timeout=15)
            return set_liked(self.db, self.ident, actors[0], False)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one, two = pool.submit(edit), pool.submit(unlike)
            one.result()
            two.result()
        row = self.db.posts.find_one({"_id": self.ident})
        self.assertEqual((row["body"], row["revision"], row["likes"]), ("修改正文", 1, 9))
        self.assertEqual(set(row["liked_by"]), set(actors[1:]))
        self.assertTrue(check_database(self.db)["ok"])

    def test_deactivation_and_invalid_requests_do_not_mutate(self):
        set_liked(self.db, self.ident, self.ids[1], True)
        set_user_status(self.db, self.ids[1], False)
        before = snapshot(self.db)
        for liked in (True, False):
            with self.assertRaises(BusinessError) as error:
                set_liked(self.db, self.ident, self.ids[1], liked)
            self.assertEqual(error.exception.status, 403)
        for post_id, actor in ((self.ident, ObjectId()), (ObjectId(), self.ids[0])):
            with self.assertRaises(BusinessError) as error:
                set_liked(self.db, post_id, actor, True)
            self.assertEqual(error.exception.status, 404)
        self.assertEqual(snapshot(self.db), before)

    def test_backup_roundtrip_preserves_likes(self):
        self.db.posts.update_one({"_id": self.ident}, {"$set": {"base_likes": 600, "likes": 600}})
        self._parallel(self.ids[1:], True)
        before = snapshot(self.db)
        with tempfile.TemporaryDirectory() as directory:
            folder = backup_database(self.db, directory)
            restored = select_database(self.client, RESTORE_DB)
            self.assertTrue(restore_database(restored, folder, True, RESTORE_DB)["ok"])
            self.assertEqual(snapshot(restored), before)
            self.assertEqual(set_liked(restored, self.ident, self.ids[1], False)["likes"], 609)

    def test_http_contract(self):
        browser = create_app(self.db).test_client()
        path = f"/api/posts/{self.ident}/likes"
        payload = {"operator_id": str(self.ids[1])}
        for method, total, changed in (("post", 1, 1), ("post", 1, 0),
                                       ("delete", 0, 1), ("delete", 0, 0)):
            result = getattr(browser, method)(path, json=payload)
            self.assertEqual(result.status_code, 200)
            self.assertEqual((result.json["likes"], result.json["modified"]), (total, changed))
            self.assertNotIn("liked_by", result.json)
        for payload in ({}, [], {"operator_id": "bad"}, {"operator_id": str(self.ids[1]), "likes": 42}):
            self.assertEqual(browser.post(path, json=payload).status_code, 400)
        self.assertEqual(browser.post("/api/posts/invalid/likes",
            json={"operator_id": str(self.ids[0])}).status_code, 400)
        set_user_status(self.db, self.ids[1], False)
        self.assertEqual(browser.post(path, json={"operator_id": str(self.ids[1])}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
