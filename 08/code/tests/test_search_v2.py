import sys, unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from mongo_config import connect, TEST_DB
from data_model import seed_database
from features import search_posts, add_tag, remove_tag
from schema import render_content
from indexes import verify_indexes, configure_indexes, text_indexes, set_text_definition
from posts import create_post, update_post
from users import set_user_status
from app import create_app
from errors import BusinessError


class TestSearchV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = cls.client[TEST_DB]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        seed_database(self.db, True, TEST_DB, 2)
        self.actor = self.db.users.find_one()["_id"]

    def test_baseline_and_combination(self):
        self.assertTrue(all(verify_indexes(self.db).values()))
        self.assertEqual(search_posts(self.db)["total"], 650)
        self.assertEqual(
            search_posts(self.db, None, tag="火锅")["total"],
            self.db.posts.count_documents({"tags": "火锅"}),
        )
        self.assertEqual(search_posts(self.db, "美食", tag="火锅")["total"], 83)
        first = search_posts(self.db, limit=3)["items"]
        second = search_posts(self.db, limit=3, page=2)["items"]
        self.assertFalse({p["_id"] for p in first} & {p["_id"] for p in second})

    def test_weight_order_and_old_index_rejected(self):
        for title, body, tags in [
            ("uniquetoken", "other", []),
            ("other", "other", ["uniquetoken"]),
            ("other", "uniquetoken", []),
        ]:
            create_post(self.db, self.actor, dict(title=title, body=body, tags=tags))
        found = search_posts(self.db, "uniquetoken")["items"]
        self.assertEqual([p["title"] for p in found], ["uniquetoken", "other", "other"])
        self.assertGreater(found[1]["score"], found[2]["score"])
        old = text_indexes(self.db)[0]
        self.db.posts.create_index("likes")
        configure_indexes(self.db, 1, replace=True)
        self.assertFalse(verify_indexes(self.db)["posts.content"])
        with self.assertRaises(ValueError):
            configure_indexes(self.db, 2)
        set_text_definition(self.db, old)
        self.assertTrue(verify_indexes(self.db)["posts.content"])
        self.assertIn("likes_1", self.db.posts.index_information())

    def test_atomic_tag_body_and_permissions(self):
        post = create_post(self.db, self.actor, dict(body="unique_body", tags=[]))
        ident = post["_id"]

        def add(word):
            return add_tag(self.db, ident, word, self.actor)

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(add, ["tag_one", "tag_two", "tag_one", "tag_three"]))
        row = self.db.posts.find_one({"_id": ident})
        self.assertEqual(len(row["tags"]), 3)
        self.assertEqual(row["content"], render_content(row["body"], row["tags"]))
        self.assertEqual(add("tag_one")["modified"], 0)
        other = self.db.users.find_one({"_id": {"$ne": self.actor}})["_id"]
        with self.assertRaises(BusinessError):
            add_tag(self.db, ident, "bad", other)
        set_user_status(self.db, self.actor, False)
        with self.assertRaises(BusinessError):
            remove_tag(self.db, ident, "tag_one", self.actor)
        set_user_status(self.db, self.actor, True)
        remove_tag(self.db, ident, row["tags"], self.actor)
        self.assertEqual(
            self.db.posts.find_one({"_id": ident})["content"], "unique_body"
        )

    def test_http_tags_only_and_required_actor(self):
        browser = create_app(self.db).test_client()
        self.assertEqual(
            browser.get("/api/posts/search?tag=火锅").json["total"],
            self.db.posts.count_documents({"tags": "火锅"}),
        )
        post = create_post(self.db, self.actor, dict(body="test"))
        url = f'/api/posts/{post["_id"]}/tags'
        self.assertEqual(browser.post(url, json={"tag": "x"}).status_code, 400)
        self.assertEqual(
            browser.post(
                url, json={"tags": [" x ", "x"], "operator_id": str(self.actor)}
            ).json["tags"],
            ["x"],
        )
        self.assertEqual(
            browser.delete(url, json={"tag": "x", "operator_id": str(self.actor)}).json[
                "tags"
            ],
            [],
        )

    def test_unknown_text_index_is_never_replaced(self):
        current = text_indexes(self.db)[0]
        self.db.posts.drop_index(current["name"])
        self.db.posts.create_index([("body", "text")], name="custom_body_text")
        before = text_indexes(self.db)
        with self.assertRaisesRegex(ValueError, "未知"):
            configure_indexes(self.db, 2, replace=True)
        self.assertEqual(text_indexes(self.db), before)
        from migration import migrate_database
        from backup_restore import snapshot

        original_documents = snapshot(self.db)
        with self.assertRaisesRegex(ValueError, "未知"):
            migrate_database(self.db, apply=True, confirmation=TEST_DB)
        self.assertEqual(snapshot(self.db), original_documents)
        set_text_definition(self.db, current)

    def test_tag_remove_preserves_keyword_in_body_and_revisions(self):
        post = create_post(
            self.db, self.actor, {"body": "bodytoken", "tags": ["bodytoken"]}
        )
        add_tag(self.db, post["_id"], "addedtoken", self.actor)
        before = self.db.posts.find_one({"_id": post["_id"]})
        self.assertEqual(
            add_tag(self.db, post["_id"], "addedtoken", self.actor)["modified"], 0
        )
        self.assertEqual(self.db.posts.find_one({"_id": post["_id"]}), before)
        remove_tag(self.db, post["_id"], ["addedtoken", "bodytoken"], self.actor)
        self.assertEqual(search_posts(self.db, "addedtoken")["total"], 0)
        self.assertEqual(search_posts(self.db, "bodytoken")["total"], 1)
        self.assertEqual(search_posts(self.db, None, tag="bodytoken")["total"], 0)

    def test_index_cli_upgrade_and_journal_rollback(self):
        import os
        import subprocess
        import tempfile

        root = Path(__file__).resolve().parents[3]
        self.db.posts.create_index("likes")
        with tempfile.TemporaryDirectory() as directory:
            command = [
                sys.executable,
                str(root / "08/data/init/05_text_indexes.py"),
                "--db",
                TEST_DB,
                "--confirm-db",
                TEST_DB,
                "--version",
                "1",
                "--journal",
                str(Path(directory) / "index.json"),
            ]
            result = subprocess.run(
                command, env=os.environ.copy(), capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(dict(text_indexes(self.db)[0]["weights"]), {"content": 1})
            result = subprocess.run(
                command + ["--rollback"],
                env=os.environ.copy(),
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(verify_indexes(self.db)["posts.content"])
            self.assertIn("likes_1", self.db.posts.index_information())
