"""Compare real spatial aggregation against independently counted documents."""

import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from collections import Counter
from bson import ObjectId

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "08/code/backend"))
from analytics import nearby_topics
from app import create_app
from backup_restore import snapshot
from data_model import seed_database
from features import CENTER, distance_m, nearby_users, search_posts
from mongo_config import connect, TEST_DB
from users import set_user_status, update_location


class TestNearbyTopics(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = connect()
        cls.db = cls.client[TEST_DB]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def setUp(self):
        seed_database(self.db, True, TEST_DB, 2)

    def expected(self, radius, limit=100):
        authors = {
            u["_id"]
            for u in self.db.users.find()
            if u.get("status", "active") != "inactive"
            and distance_m(CENTER, u["location"]["coordinates"]) <= radius
        }
        rows = list(self.db.posts.find({"author_id": {"$in": list(authors)}}))
        counts = Counter(t for p in rows for t in set(p["tags"]))
        topics = [
            {"tag": t, "post_count": n}
            for t, n in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[
                :limit
            ]
        ]
        return len(authors), len(rows), topics

    def check_expected(self, radius):
        result = nearby_topics(self.db, radius=radius, limit=100)
        self.assertEqual(
            (result["user_count"], result["post_count"], result["topics"]),
            self.expected(radius),
        )
        return result

    def test_v1_v2_radius_counts_and_no_top_ten_truncation(self):
        before = snapshot(self.db)
        result = self.check_expected(5000)
        self.assertEqual((result["user_count"], result["post_count"]), (15, 66))
        self.assertEqual(
            next(t["post_count"] for t in result["topics"] if t["tag"] == "美食"), 17
        )
        self.assertEqual(len(nearby_users(self.db)), 10)
        smaller = self.check_expected(3000)
        self.assertEqual((smaller["user_count"], smaller["post_count"]), (7, 30))
        self.assertEqual(snapshot(self.db), before)
        seed_database(self.db, True, TEST_DB, 1)
        self.assertEqual(nearby_topics(self.db, limit=100), result)

    def test_deactivated_author_keeps_global_posts_and_moves_out(self):
        actor = nearby_users(self.db, limit=1)[0]["_id"]
        total = search_posts(self.db)["total"]
        set_user_status(self.db, actor, False)
        hidden = self.check_expected(5000)
        self.assertEqual(hidden["user_count"], 14)
        self.assertEqual(search_posts(self.db)["total"], total)
        set_user_status(self.db, actor, True)
        update_location(self.db, actor, actor, 0, 0)
        self.assertEqual(self.check_expected(5000), hidden)

    def test_unique_per_post_empty_tags_and_stable_ties(self):
        self.db.posts.delete_many({})
        self.db.users.delete_many({})
        user = ObjectId()
        self.db.users.insert_one(
            {"_id": user, "location": {"type": "Point", "coordinates": list(CENTER)}}
        )
        self.db.posts.insert_many(
            [
                {"author_id": user, "tags": ["alpha", "alpha", "beta"]},
                {"author_id": user, "tags": []},
            ]
        )
        result = nearby_topics(self.db)
        self.assertEqual((result["user_count"], result["post_count"]), (1, 2))
        self.assertEqual(
            result["topics"],
            [{"tag": "alpha", "post_count": 1}, {"tag": "beta", "post_count": 1}],
        )
        self.assertEqual(
            nearby_topics(self.db, limit=1)["topics"], result["topics"][:1]
        )
        self.assertEqual(nearby_topics(self.db, limit=1)["post_count"], 2)

    def test_empty_region_and_author_without_posts(self):
        self.assertEqual(nearby_topics(self.db, 0, 0)["topics"], [])
        self.assertEqual(nearby_topics(self.db, 0, 0)["user_count"], 0)
        self.db.posts.delete_many({})
        result = nearby_topics(self.db)
        self.assertEqual(
            (result["user_count"], result["post_count"], result["topics"]), (15, 0, [])
        )

    def test_invalid_arguments_and_http_are_read_only(self):
        before = snapshot(self.db)
        browser = create_app(self.db).test_client()
        self.assertEqual(
            browser.get("/api/stats/nearby-tags").json, nearby_topics(self.db)
        )
        for query in (
            "limit=0",
            "limit=wat",
            "radius=-1",
            "longitude=181",
            "latitude=nan",
        ):
            self.assertEqual(
                browser.get("/api/stats/nearby-tags?" + query).status_code, 400
            )
        self.assertEqual(snapshot(self.db), before)

    def test_standalone_command_matches_business_function(self):
        before = snapshot(self.db)
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "08/code/backend/07_nearby_topics.py"),
                "--db",
                TEST_DB,
                "--radius",
                "3000",
                "--limit",
                "3",
            ],
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout), nearby_topics(self.db, radius=3000, limit=3)
        )
        self.assertEqual(snapshot(self.db), before)
