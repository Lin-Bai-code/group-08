"""#3 regressions execute the same implementation as the demonstrations."""
import sys
from pathlib import Path
import importlib.util
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, select_database, require_target, TEST_DB
from data_model import seed_database
from features import nearby_users, search_posts, demonstrate_tag_dedup, distance_m
from app import create_app

class TestMongodbFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = select_database(cls.client, TEST_DB)
        require_target(cls.db.name, TEST_DB)
        seed_database(cls.db, reset=True, confirmation=TEST_DB)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_nearby_users_sorted_by_distance(self):
        rows = nearby_users(self.db)
        self.assertEqual(len(rows), 10)
        distances = [distance_m((116.4074, 39.9042), r["location"]["coordinates"]) for r in rows]
        self.assertEqual(distances, sorted(distances))
        self.assertTrue(all(d <= 5000 for d in distances))
        self.assertEqual(nearby_users(self.db, 0, 0), [])

    def test_nearby_invalid_arguments(self):
        for kw in ({"longitude": 181}, {"latitude": -91}, {"radius": -1},
                   {"limit": 0}, {"latitude": float("nan")}):
            with self.assertRaises(ValueError):
                nearby_users(self.db, **kw)

    def test_text_search_hits_and_sorted(self):
        result = search_posts(self.db)
        self.assertEqual(result["total"], 650)
        self.assertEqual(len(result["items"]), 10)
        scores = [r["score"] for r in result["items"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(search_posts(self.db, "不存在的关键词xyz")["total"], 0)

    def test_add_to_set_deduplicates(self):
        post = self.db.posts.find_one()
        self.assertTrue(demonstrate_tag_dedup(self.db, post["_id"]))
        self.assertEqual(post, self.db.posts.find_one({"_id": post["_id"]}))

    def test_existing_tag_is_preserved(self):
        post = self.db.posts.find_one()
        self.assertTrue(demonstrate_tag_dedup(self.db, post["_id"], post["tags"][0]))
        self.assertEqual(post, self.db.posts.find_one({"_id": post["_id"]}))

    def test_demonstrations_use_test_database(self):
        path = Path(__file__).resolve().parents[1] / "backend/01_mongodb_demo.py"
        spec = importlib.util.spec_from_file_location("demo", path)
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        for function in (demo.demo_nearby_users, demo.demo_text_search, demo.demo_add_to_set):
            self.assertTrue(function(self.client, TEST_DB))

    def test_legacy_profile(self):
        row = nearby_users(self.db, limit=1)[0]
        self.db.users.update_one({"_id": row["_id"]}, {"$unset": {"nickname": "", "gender": ""}})
        try:
            old = create_app(self.db).test_client().get("/api/nearby?limit=1").json[0]
            self.assertEqual(old["nickname"], row["username"])
            self.assertEqual(old["gender"], "未填写")
        finally:
            self.db.users.update_one({"_id": row["_id"]}, {"$set": {
                "nickname": row["nickname"], "gender": row["gender"]}})

    def test_http_integration(self):
        browser = create_app(self.db).test_client()
        self.assertEqual(browser.get("/health").status_code, 200)
        rows = browser.get("/api/nearby").json
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r["nickname"] and r["gender"] for r in rows))
        items = browser.get("/api/posts/search").json["items"]
        self.assertTrue(all(isinstance(r["likes"], int) for r in items))
        self.assertEqual(items, browser.get("/api/posts/search").json["items"])
        self.assertEqual(browser.get("/api/posts/search").json["total"], 650)
        self.assertEqual(browser.get("/api/nearby?limit=0").status_code, 400)
        self.assertEqual(browser.post("/api/posts/invalid/tags", json={"tag": "x"}).status_code, 400)
        actor = self.db.users.find_one()["_id"]
        ident = self.db.posts.insert_one({"content": "测试", "tags": [], "author_id": actor}).inserted_id
        try:
            url = f"/api/posts/{ident}/tags"
            self.assertEqual(browser.post(url, json={"tag": "x", "operator_id": str(actor)}).json["modified"], 1)
            self.assertEqual(browser.post(url, json={"tag": "x", "operator_id": str(actor)}).json["modified"], 0)
            self.assertEqual(browser.post(url, json=[]).status_code, 400)
        finally:
            self.db.posts.delete_one({"_id": ident})
