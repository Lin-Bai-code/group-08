# -*- coding: utf-8 -*-
"""issue #3 三条验收标准的自动化测试，供 CI 执行。"""

import contextlib
import importlib.util
import io
import math
import os
import unittest

from pymongo import MongoClient

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO_PATH = os.path.join(BASE_DIR, "08", "code", "backend", "01_mongodb_demo.py")


def load_demo():
    """按文件路径加载 01_mongodb_demo.py（文件名以数字开头无法直接 import）。"""
    spec = importlib.util.spec_from_file_location("mongodb_demo", DEMO_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def haversine(lng1, lat1, lng2, lat2):
    """计算两点间球面距离（米）。"""
    radius = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


class TestMongodbFeatures(unittest.TestCase):
    """先建索引并灌入数据，再逐条验证特色查询。"""

    @classmethod
    def setUpClass(cls):
        cls.demo = load_demo()
        cls.client = MongoClient("localhost", 27017, serverSelectionTimeoutMS=5000)
        cls.client.admin.command("ping")
        # 屏蔽灌数据时的演示输出，保持 CI 日志干净
        with contextlib.redirect_stdout(io.StringIO()):
            cls.demo.ensure_indexes(cls.client)
            cls.demo.seed_database(cls.client)
        cls.db = cls.client[cls.demo.DB_NAME]

    @classmethod
    def tearDownClass(cls):
        cls.client.close()

    def test_nearby_users_sorted_by_distance(self):
        """$near 返回 5000 米内用户，且按距离由近及远。"""
        center = [116.4074, 39.9042]
        rows = list(self.db.users.find({
            "location": {"$near": {
                "$geometry": {"type": "Point", "coordinates": center},
                "$maxDistance": 5000,
            }}
        }).limit(10))
        self.assertTrue(1 <= len(rows) <= 10)
        distances = [
            haversine(center[0], center[1],
                      r["location"]["coordinates"][0], r["location"]["coordinates"][1])
            for r in rows
        ]
        self.assertEqual(distances, sorted(distances))
        self.assertTrue(all(d <= 5000 for d in distances))

    def test_text_search_hits_and_sorted(self):
        """$text 搜索“美食”命中 600+，且 textScore 降序。"""
        total = self.db.posts.count_documents({"$text": {"$search": "美食"}})
        self.assertGreaterEqual(total, 600)
        rows = list(self.db.posts.find(
            {"$text": {"$search": "美食"}},
            {"score": {"$meta": "textScore"}},
        ).sort([("score", {"$meta": "textScore"})]).limit(10))
        scores = [r["score"] for r in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_add_to_set_deduplicates(self):
        """$addToSet 重复插入同一标签时数组长度不增加。"""
        post = self.db.posts.find_one({}, {"tags": 1})
        before = len(post["tags"])
        tag = "测试标签_去重验证"
        for _ in range(2):
            self.db.posts.update_one({"_id": post["_id"]}, {"$addToSet": {"tags": tag}})
        after = self.db.posts.find_one({"_id": post["_id"]})["tags"]
        self.assertEqual(len(after), before + 1)
        self.assertEqual(after.count(tag), 1)
        # 还原数据，避免影响其他用例
        self.db.posts.update_one({"_id": post["_id"]}, {"$pull": {"tags": tag}})


if __name__ == "__main__":
    unittest.main()
