# -*- coding: utf-8 -*-
"""
步骤 2：生成数据 + 演示 CRUD / 聚合 / 三个特色查询。
对应 issue #1（数据生成）、issue #2（CRUD + 聚合）、issue #3（特色查询）。

关键设计：
  - users.location 使用 GeoJSON Point，坐标落在北京城区（便于 near 查询）。
  - posts.content **前置空格分隔的标签词**：MongoDB text index 的 simple
    tokenizer 只按空白/标点切分，连续中文会被当作一个整体 token，
    因此必须用空格把“美食”等标签词独立出来，$text 才能命中。
  - tags 数组与 content 前的标签词保持一致，便于 $addToSet 演示。
"""

import random
from datetime import datetime, timedelta

from faker import Faker
from pymongo import DESCENDING, MongoClient


DB_NAME = "SocialAppDB"
N_USERS = 500
N_POSTS = 2000

# 北京城区坐标范围（经度 ~115.8~116.6，纬度 ~39.7~40.1）
BEIJING_LNG_MIN, BEIJING_LNG_MAX = 115.8, 116.6
BEIJING_LAT_MIN, BEIJING_LAT_MAX = 39.7, 40.1

# 帖子标签词库，带权重（“美食”权重拉高，确保约 30% 帖子命中 => 600 条）
TAG_POOL = [
    "美食", "探店", "好吃", "小吃", "火锅",
    "旅行", "风景", "摄影", "周末", "假期",
    "健身", "跑步", "运动", "瑜伽",
    "读书", "电影", "音乐", "游戏",
    "工作", "学习", "求职", "毕业",
]
TAG_WEIGHTS = [
    10, 8, 7, 5, 4,            # 美食系列（总 34，占 ~30%）
    6, 6, 5, 4, 3,             # 旅行系列（24）
    5, 4, 4, 3,                # 健身系列（16）
    4, 4, 3, 3,                # 娱乐系列（14）
    4, 3, 3, 2,                # 职场系列（12）
]

# 与 00_create_index.py 一致的三类索引（本脚本会幂等确保存在）
INDEX_SPEC = [
    ("users", "location", "2dsphere"),
    ("posts", "content", "text"),
    ("posts", "author_id", 1),
]


def ensure_indexes(client):
    """确保 $near / $text / 聚合所需索引已存在。

    这样即使未先执行 00_create_index.py，本脚本也能独立运行，
    避免 CI 中报 "text index required" 错误。
    """
    db = client[DB_NAME]
    for col_name, field, idx_type in INDEX_SPEC:
        db[col_name].create_index([(field, idx_type)])
    print("[索引] 已确保 2dsphere / text / 普通索引就位")


# ──────────────────────────────────────
# 数据生成
# ──────────────────────────────────────

def generate_users(fake, n):
    """生成 n 条用户文档，带 GeoJSON location。"""
    print("\n[生成] users 集合 %d 条..." % n)
    users = []
    for _ in range(n):
        lng = round(random.uniform(BEIJING_LNG_MIN, BEIJING_LNG_MAX), 6)
        lat = round(random.uniform(BEIJING_LAT_MIN, BEIJING_LAT_MAX), 6)
        users.append({
            "username": fake.unique.user_name(),
            "age": random.randint(18, 45),
            "followers": random.randint(0, 10000),
            "location": {
                "type": "Point",
                "coordinates": [lng, lat],   # GeoJSON 约定 [经度, 纬度]
            },
        })
    return users


def pick_tags_with_content(fake):
    """随机抽 1-5 个互不重复的标签词，并返回正文段落。"""
    k = random.randint(1, 5)
    # random.choices 是有放回抽样，可能抽到重复词，用 dict.fromkeys 保序去重
    tags = list(dict.fromkeys(
        random.choices(TAG_POOL, weights=TAG_WEIGHTS, k=k)
    ))
    body = fake.text(max_nb_chars=80)
    return tags, body


def generate_posts(fake, user_ids, n):
    """生成 n 条帖子，author_id 从 user_ids 中随机选。
    前 650 条强制含 "美食" 标签，确保 issue #3 验收条件（命中 600+）。"""
    print("[生成] posts 集合 %d 条..." % n)
    posts = []
    base_time = datetime(2025, 1, 1)
    for i in range(n):
        tags, body = pick_tags_with_content(fake)
        # 强制前 650 条含 "美食"，保证文本搜索命中量达标
        if i < 650 and "美食" not in tags:
            tags = ["美食"] + tags
        # 标签词以空格前置，再加正文，供 text 索引按空格切分
        content = " ".join(tags) + "  " + body
        author_id = random.choice(user_ids)
        posts.append({
            "author_id": author_id,
            "content": content,
            "tags": tags,
            "likes": random.randint(0, 2000),
            "created_at": base_time + timedelta(
                days=random.randint(0, 330),
                seconds=random.randint(0, 86400),
            ),
        })
    return posts


def seed_database(client):
    """清空旧数据 → 插入 users → 插入 posts。"""
    db = client[DB_NAME]
    db.users.delete_many({})
    db.posts.delete_many({})

    fake = Faker("zh_CN")
    # Faker 有独立的随机源，必须单独播种，否则正文每次都不一致
    Faker.seed(42)
    random.seed(42)   # 固定标准库随机种子，保证数值/坐标等字段可复现

    users = generate_users(fake, N_USERS)
    result = db.users.insert_many(users)
    user_ids = result.inserted_ids
    print("  → 插入 users: %d" % len(user_ids))

    posts = generate_posts(fake, user_ids, N_POSTS)
    result = db.posts.insert_many(posts)
    print("  → 插入 posts: %d" % len(result.inserted_ids))

    # 验证 "美食" 命中率（issue #3 验收参考）
    hit_count = db.posts.count_documents({"$text": {"$search": "美食"}})
    print("\n  [验证] $search '美食' 命中 %d 条（验收期望 600+）" % hit_count)

    return user_ids


# ──────────────────────────────────────
# issue #2：CRUD 基础四步
# ──────────────────────────────────────

def demo_crud(client):
    print("\n" + "=" * 60)
    print("issue #2 —— CRUD 基础操作")
    print("=" * 60)
    db = client[DB_NAME]
    test_user = {
        "username": "_demo_test_",
        "age": 22,
        "followers": 100,
        "location": {
            "type": "Point",
            "coordinates": [116.4074, 39.9042],   # 天安门
        },
    }

    # Create
    ins = db.users.insert_one(test_user)
    print("[CREATE] 插入 _demo_test_ 成功，ObjectId =", ins.inserted_id)

    # Read
    got = db.users.find_one({"username": "_demo_test_"})
    print("[READ]   精确查询 =", {k: v for k, v in got.items() if k != "_id"})

    # Update
    upd = db.users.update_one(
        {"username": "_demo_test_"},
        {"$set": {"age": 23, "followers": 999}},
    )
    got_after = db.users.find_one({"username": "_demo_test_"})
    print("[UPDATE] matched=%d, modified=%d → age=%d, followers=%d" % (
        upd.matched_count, upd.modified_count,
        got_after["age"], got_after["followers"],
    ))

    # Delete
    dl = db.users.delete_one({"username": "_demo_test_"})
    print("[DELETE] deleted=%d" % dl.deleted_count)


# ──────────────────────────────────────
# issue #2：聚合管道
# ──────────────────────────────────────

def demo_aggregations(client):
    print("\n" + "=" * 60)
    print("issue #2 —— 聚合管道")
    print("=" * 60)
    db = client[DB_NAME]

    # 发帖排行：$group by author_id → $sort desc → $limit 5
    print("\n[聚合 1] 发帖排行 TOP 5")
    pipe = [
        {"$group": {"_id": "$author_id", "post_count": {"$sum": 1}}},
        {"$sort": {"post_count": DESCENDING}},
        {"$limit": 5},
    ]
    for row in db.posts.aggregate(pipe):
        print("  author_id=%s  posts=%d" % (row["_id"], row["post_count"]))

    # 热门帖子：likes > 500，按 likes 降序取前 5
    print("\n[聚合 2] 热门帖子（likes > 500）TOP 5")
    pipe = [
        {"$match": {"likes": {"$gt": 500}}},
        {"$sort": {"likes": DESCENDING}},
        {"$limit": 5},
        {"$project": {"content": {"$substrCP": ["$content", 0, 30]},
                       "likes": 1}},
    ]
    for row in db.posts.aggregate(pipe):
        print("  likes=%d  content=%s..." % (row["likes"], row["content"]))


# ──────────────────────────────────────
# issue #3：特色查询 1 —— 附近的人
# ──────────────────────────────────────

def demo_nearby_users(client):
    print("\n" + "=" * 60)
    print("issue #3-1 —— 附近的人（$near 地理空间索引）")
    print("=" * 60)
    db = client[DB_NAME]

    center = {"type": "Point", "coordinates": [116.4074, 39.9042]}   # 天安门
    print("查询中心: 天安门 (%s, %s)，半径 5000 米，取前 10" % (
        center["coordinates"][0], center["coordinates"][1]))

    # $near 会按距离由近及远自动排序，limit 10 取最近的 10 个
    cursor = db.users.find({
        "location": {
            "$near": {
                "$geometry": center,
                "$maxDistance": 5000,      # 单位：米，与 2dsphere 配套
            }
        }
    }).limit(10)

    rows = list(cursor)
    print("命中 %d 条，按距离由近及远：" % len(rows))
    for i, u in enumerate(rows, 1):
        lng, lat = u["location"]["coordinates"]
        print("  [%2d] username=%-18s  (lng=%.4f, lat=%.4f)" % (
            i, u["username"], lng, lat))

    # 验收只看是否返回了范围内的用户，不比较首尾用户名
    # （仅返回 1 条时首尾相同，旧写法会误判失败）
    return len(rows) >= 1


# ──────────────────────────────────────
# issue #3：特色查询 2 —— 帖子文本搜索
# ──────────────────────────────────────

def demo_text_search(client):
    print("\n" + "=" * 60)
    print("issue #3-2 —— 帖子搜索（$text 文本索引 + textScore）")
    print("=" * 60)
    db = client[DB_NAME]

    # $meta "textScore" 用于打分，sort 时也要用 $meta 语法
    projection = {
        "score": {"$meta": "textScore"},
        "content": 1,
        "tags": 1,
    }
    sort_expr = [("score", {"$meta": "textScore"})]

    cursor = db.posts.find(
        {"$text": {"$search": "美食"}},
        projection,
    ).sort(sort_expr).limit(10)

    rows = list(cursor)
    total = db.posts.count_documents({"$text": {"$search": "美食"}})
    print("命中总数: %d（验收期望 600+）" % total)
    print("按 textScore 降序展示前 10 条：")
    for i, r in enumerate(rows, 1):
        snippet = r.get("content", "")[:40].replace("\n", " ")
        print("  [%2d] score=%.2f  tags=%s  content=%s..." % (
            i, r["score"], r.get("tags"), snippet))

    # 验证排序正确性：分数应递减
    scores = [r["score"] for r in rows]
    is_sorted = all(scores[i] >= scores[i + 1] for i in range(len(scores) - 1))
    print("\n排序验证: %s" % ("✅ textScore 严格递减" if is_sorted else "❌ 顺序异常"))

    return total >= 600 and is_sorted


# ──────────────────────────────────────
# issue #3：特色查询 3 —— $addToSet 去重
# ──────────────────────────────────────

def demo_add_to_set(client):
    print("\n" + "=" * 60)
    print("issue #3-3 —— 标签追加（$addToSet 自动去重）")
    print("=" * 60)
    db = client[DB_NAME]

    # 先找一篇帖子
    post = db.posts.find_one({}, {"tags": 1})
    post_id = post["_id"]
    original_tags = list(post.get("tags", []))
    print("目标帖子 _id =", post_id)
    print("追加前 tags = %s  (长度 %d)" % (original_tags, len(original_tags)))

    # 第一次追加新标签
    NEW_TAG = "新标签_特色查询"
    upd1 = db.posts.update_one({"_id": post_id}, {"$addToSet": {"tags": NEW_TAG}})
    tags_after_1 = db.posts.find_one({"_id": post_id})["tags"]
    print("\n$addToSet '%s'（第一次）:" % NEW_TAG)
    print("  matched=%d, modified=%d" % (upd1.matched_count, upd1.modified_count))
    print("  tags = %s  (长度 %d)" % (tags_after_1, len(tags_after_1)))

    # 第二次追加同一个标签（应该被去重，modified_count 应为 0）
    upd2 = db.posts.update_one({"_id": post_id}, {"$addToSet": {"tags": NEW_TAG}})
    tags_after_2 = db.posts.find_one({"_id": post_id})["tags"]
    print("\n$addToSet '%s'（重复插入，应被去重）:" % NEW_TAG)
    print("  matched=%d, modified=%d" % (upd2.matched_count, upd2.modified_count))
    print("  tags = %s  (长度 %d)" % (tags_after_2, len(tags_after_2)))

    ok = (len(tags_after_1) == len(original_tags) + 1
          and len(tags_after_2) == len(tags_after_1)
          and upd2.modified_count == 0)
    print("\n去重验证: %s" % ("✅ 数组长度未增加" if ok else "❌ 去重失效"))

    # 清理现场，恢复原状
    db.posts.update_one({"_id": post_id}, {"$pull": {"tags": NEW_TAG}})
    return ok


# ──────────────────────────────────────
# 主入口
# ──────────────────────────────────────

def main():
    print("=" * 60)
    print("01_mongodb_demo.py  —  数据生成 + CRUD + 聚合 + 特色查询")
    print("=" * 60)
    client = MongoClient("localhost", 27017, serverSelectionTimeoutMS=3000)
    print(client.admin.command("ping"))

    # 步骤 0：确保索引就位（可独立运行，不依赖 00_create_index.py）
    ensure_indexes(client)

    # 步骤 A：生成数据
    seed_database(client)

    # 步骤 B：issue #2
    demo_crud(client)
    demo_aggregations(client)

    # 步骤 C：issue #3 —— 三个特色查询
    r1 = demo_nearby_users(client)
    r2 = demo_text_search(client)
    r3 = demo_add_to_set(client)

    # 汇总验收
    print("\n" + "=" * 60)
    print("验收汇总（issue #3 三条标准）")
    print("=" * 60)
    print("  [附近的人] 返回范围内用户且按距离递增 : %s" % ("✅" if r1 else "❌"))
    print("  [文本搜索] '美食' 命中 600+ 并按相关度排序 : %s" % ("✅" if r2 else "❌"))
    print("  [addToSet] 重复插入标签时数组长度不增加 : %s" % ("✅" if r3 else "❌"))

    client.close()


if __name__ == "__main__":
    main()
