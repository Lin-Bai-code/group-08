"""Real MongoDB post lifecycle and ownership regression tests."""
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, select_database, TEST_DB, RESTORE_DB
from indexes import ensure_indexes
from users import create_user, set_user_status
from posts import create_post, get_post, list_posts, update_post, delete_post
from errors import BusinessError
from app import create_app
from backup_restore import backup_database, restore_database, snapshot


class TestPosts(unittest.TestCase):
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
        self.a = create_user(self.db, {"username": "post_a", "longitude": 116.4, "latitude": 39.9})["_id"]
        self.b = create_user(self.db, {"username": "post_b", "longitude": 116.4, "latitude": 39.9})["_id"]
        self.post = create_post(self.db, self.a, {"title": "标题", "body": "纯正文", "tags": ["美食", " 美食 ", "摄影"]})

    def test_crud_and_content(self):
        self.assertEqual(self.post["content"], "摄影 美食  纯正文")
        self.assertNotIn("liked_by", self.post)
        before = self.db.posts.find_one({"_id": self.post["_id"]})
        changed = update_post(self.db, self.post["_id"], self.a,
                              {"body": "新版正文", "tags": []}, 0)
        self.assertEqual(changed["content"], "新版正文")
        self.assertEqual(changed["revision"], 1)
        self.assertEqual(changed["created_at"], before["created_at"])
        self.assertEqual(delete_post(self.db, self.post["_id"], self.a)["deleted"], 1)
        with self.assertRaises(BusinessError) as error:
            get_post(self.db, self.post["_id"])
        self.assertEqual(error.exception.status, 404)

    def test_ownership_and_deactivation_preserve_history(self):
        original = snapshot(self.db)
        for call in (lambda: update_post(self.db, self.post["_id"], self.b, {"title": "盗改"}, 0),
                     lambda: delete_post(self.db, self.post["_id"], self.b)):
            with self.assertRaises(BusinessError) as error:
                call()
            self.assertEqual(error.exception.status, 403)
        self.assertEqual(original, snapshot(self.db))
        set_user_status(self.db, self.a, False)
        for call in (lambda: create_post(self.db, self.a, {"body": "不能发"}),
                     lambda: delete_post(self.db, self.post["_id"], self.a)):
            with self.assertRaises(BusinessError) as error:
                call()
            self.assertEqual(error.exception.status, 403)
        self.assertEqual(get_post(self.db, self.post["_id"])["author"]["nickname"], "已停用用户")
        self.assertEqual(list_posts(self.db)["total"], 1)
        set_user_status(self.db, self.a, True)
        self.assertEqual(delete_post(self.db, self.post["_id"], self.a)["deleted"], 1)

    def test_stable_pagination_and_author_filter(self):
        for _ in range(4):
            create_post(self.db, self.a, {"body": "同一时间"})
        create_post(self.db, self.b, {"body": "其他作者"})
        self.db.posts.update_many({}, {"$set": {"created_at": datetime(2025, 1, 1)}})
        expected = [p["_id"] for p in self.db.posts.find({"author_id": self.a}).sort("_id", -1)]
        pages = [list_posts(self.db, page=i, limit=2, author_id=self.a) for i in (1, 2, 3)]
        self.assertTrue(all(p["total"] == 5 for p in pages))
        self.assertEqual([r["_id"] for p in pages for r in p["items"]], expected)
        self.assertTrue(all("location" not in r["author"] and "bio" not in r["author"]
                            for p in pages for r in p["items"]))

    def test_conflicting_edits_and_independent_likes(self):
        ident = self.post["_id"]
        self.db.posts.update_one({"_id": ident}, {"$set": {"liked_by": [self.b], "likes": 1}})
        def edit(value):
            try:
                update_post(self.db, ident, self.a, {"body": value}, 0)
                return 200
            except BusinessError as error:
                return error.status
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(edit, ("甲", "乙"))), [200, 409])
        row = self.db.posts.find_one({"_id": ident})
        self.assertEqual((row["likes"], row["liked_by"], row["revision"]), (1, [self.b], 1))

    def test_empty_posts_roundtrip(self):
        delete_post(self.db, self.post["_id"], self.a)
        before = snapshot(self.db)
        with tempfile.TemporaryDirectory() as directory:
            folder = backup_database(self.db, directory)
            restore = select_database(self.client, RESTORE_DB)
            self.assertTrue(restore_database(restore, folder, True, RESTORE_DB)["ok"])
            self.assertEqual(snapshot(restore), before)

    def test_http_contract_and_validation(self):
        browser = create_app(self.db).test_client()
        self.assertEqual(browser.post("/api/posts", json={"operator_id": str(self.a), "body": "HTTP帖子"}).status_code, 201)
        path = "/api/posts/" + str(self.post["_id"])
        self.assertEqual(browser.get(path).status_code, 200)
        self.assertEqual(browser.get("/api/posts?limit=1").json["total"], 2)
        for payload in ({"body": "无操作者"}, {"operator_id": str(self.a), "body": " "},
                        {"operator_id": str(self.a), "body": "x", "author_id": str(self.b)}):
            self.assertEqual(browser.post("/api/posts", json=payload).status_code, 400)
        self.assertEqual(browser.patch(path, json={"operator_id": str(self.b), "revision": 0, "title": "x"}).status_code, 403)
        self.assertEqual(browser.patch(path, json={"operator_id": str(self.a), "revision": 0, "title": "new"}).status_code, 200)
        self.assertEqual(browser.patch(path, json={"operator_id": str(self.a), "revision": 0, "title": "stale"}).status_code, 409)
        self.assertEqual(browser.delete(path, json={"operator_id": str(self.a)}).status_code, 200)
        self.assertEqual(browser.get(path).status_code, 404)
        self.assertEqual(browser.get("/api/posts/invalid").status_code, 400)


if __name__ == "__main__":
    unittest.main()
