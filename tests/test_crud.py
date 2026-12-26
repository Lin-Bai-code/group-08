# -*- coding: utf-8 -*-
"""
后端 CRUD 与聚合自动化测试（unittest）
运行方式：python -m unittest discover -s tests -v

说明：
- 连接 CI 提供的 MongoDB（localhost:27017，库 SocialAppDB_Test）。
- 所有测试文档使用独立标记（用户名 crud_test_user、作者编号 999、标签 unittest），
  setUp / tearDown 自动清理，不污染业务数据。
"""
import os
import sys
import unittest
from datetime import datetime

# 把后端代码目录加入导入路径（08/code/backend）
BACKEND_DIR = os.path.join(os.path.dirname(__file__), "..", "08", "code", "backend")
sys.path.insert(0, os.path.abspath(BACKEND_DIR))

from mongo_config import connect, select_database, require_target, TEST_DB
client = connect()
db = select_database(client, TEST_DB)
require_target(db.name, TEST_DB)
users, posts = db.users, db.posts

TEST_USERNAME = "crud_test_user"
TEST_AUTHOR_ID = 999
TEST_TAG = "unittest"


class TestConnection(unittest.TestCase):
    """数据库连通性"""

    def test_ping(self):
        result = db.client.admin.command("ping")
        self.assertEqual(result.get("ok"), 1.0)


class TestUserCRUD(unittest.TestCase):
    """用户文档增删改查"""

    def setUp(self):
        users.delete_many({"username": TEST_USERNAME})
        posts.delete_many({"author_id": TEST_AUTHOR_ID, "tags": TEST_TAG})

    def tearDown(self):
        users.delete_many({"username": TEST_USERNAME})
        posts.delete_many({"author_id": TEST_AUTHOR_ID, "tags": TEST_TAG})

    def test_create_and_read(self):
        doc = {
            "username": TEST_USERNAME,
            "nickname": "测试用户",
            "age": 20,
            "gender": "男",
            "phone": "13800000000",
            "location": {"type": "Point", "coordinates": [113.55, 22.35]},
            "register_date": datetime.now(),
            "followers": 0,
        }
        result = users.insert_one(doc)
        self.assertIsNotNone(result.inserted_id)

        saved = users.find_one({"username": TEST_USERNAME})
        self.assertIsNotNone(saved)
        self.assertEqual(saved["nickname"], "测试用户")
        self.assertEqual(saved["age"], 20)

    def test_update(self):
        users.insert_one({"username": TEST_USERNAME, "age": 20, "followers": 0})
        users.update_one(
            {"username": TEST_USERNAME},
            {"$set": {"age": 21, "followers": 100}},
        )
        saved = users.find_one({"username": TEST_USERNAME})
        self.assertEqual(saved["age"], 21)
        self.assertEqual(saved["followers"], 100)

    def test_delete(self):
        users.insert_one({"username": TEST_USERNAME, "age": 20})
        users.delete_one({"username": TEST_USERNAME})
        self.assertIsNone(users.find_one({"username": TEST_USERNAME}))


class TestPostAggregation(unittest.TestCase):
    """帖子聚合排行与热门筛选"""

    def setUp(self):
        posts.delete_many({"tags": TEST_TAG})
        posts.insert_many([
            {"author_id": TEST_AUTHOR_ID, "content": "测试帖子一", "tags": [TEST_TAG],
             "likes": 600, "comments": 10, "created_at": datetime.now()},
            {"author_id": TEST_AUTHOR_ID, "content": "测试帖子二", "tags": [TEST_TAG],
             "likes": 800, "comments": 20, "created_at": datetime.now()},
            {"author_id": 998, "content": "其他作者", "tags": [TEST_TAG],
             "likes": 700, "comments": 5, "created_at": datetime.now()},
        ])

    def tearDown(self):
        posts.delete_many({"tags": TEST_TAG})

    def test_group_count(self):
        pipeline = [
            {"$match": {"tags": TEST_TAG}},
            {"$group": {"_id": "$author_id", "count": {"$sum": 1}}},
            {"$sort": {"count": -1}},
            {"$limit": 5},
        ]
        rows = list(posts.aggregate(pipeline))
        self.assertTrue(len(rows) >= 1)
        count_by_author = {r["_id"]: r["count"] for r in rows}
        self.assertEqual(count_by_author[TEST_AUTHOR_ID], 2)

    def test_hot_posts_sorted(self):
        rows = list(posts.find({"tags": TEST_TAG, "likes": {"$gt": 500}}).sort("likes", -1).limit(5))
        self.assertTrue(len(rows) >= 2)
        likes = [r["likes"] for r in rows]
        self.assertEqual(likes, sorted(likes, reverse=True))


if __name__ == "__main__":
    unittest.main()
