"""
作业二 #2：文档增删改查（CRUD）与聚合统计
对应任务：
  1. 基础 CRUD：insert_one / find_one / update_one($set) / delete_one，逐步打印结果
  2. 聚合管道：$group 按 author_id 统计发帖数，$sort 降序，$limit 取前 5
  3. 范围查询：likes > 500 的热门帖子，按点赞降序取前 5
说明：CRUD 使用独立测试文档，演示结束后删除，不污染 users / posts 真实数据。
"""
from datetime import datetime
from pprint import pprint
from mongo_config import db, users, posts

TEST_USERNAME = "crud_test"


def crud_demo():
    print("\n" + "=" * 50)
    print("【1. 基础 CRUD 演示】")
    print("=" * 50)

    # Create：插入一条测试用户文档
    new_user = {
        "username": TEST_USERNAME,
        "nickname": "CRUD测试用户",
        "age": 20,
        "gender": "男",
        "phone": "13800000001",
        "location": {"type": "Point", "coordinates": [113.55, 22.35]},
        "register_date": datetime.now(),
        "followers": 0,
    }
    result = users.insert_one(new_user)
    print(f"\n[Create] 插入成功，ObjectId = {result.inserted_id}")
    print("插入的文档：")
    pprint(new_user)

    # Read：按 username 精确查询
    user = users.find_one({"username": TEST_USERNAME})
    print(f"\n[Read] 按 username={TEST_USERNAME} 查到：")
    pprint(user)

    # Update：$set 修改年龄和粉丝数，先记录修改前的值
    before = users.find_one({"username": TEST_USERNAME})
    users.update_one(
        {"username": TEST_USERNAME},
        {"$set": {"age": 21, "followers": 100}},
    )
    after = users.find_one({"username": TEST_USERNAME})
    print(f"\n[Update] 修改前：age={before['age']}, followers={before['followers']}")
    print(f"[Update] 修改后：age={after['age']}, followers={after['followers']}")

    # Delete：删除测试文档并再次查询确认
    users.delete_one({"username": TEST_USERNAME})
    deleted = users.find_one({"username": TEST_USERNAME})
    print(f"\n[Delete] 删除后再次查询，结果 = {deleted}（None 表示已删除）")


def aggregation_demo():
    print("\n" + "=" * 50)
    print("【2. 聚合管道：发帖数 TOP5】")
    print("=" * 50)
    pipeline = [
        {"$group": {"_id": "$author_id", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5},
    ]
    rank = list(posts.aggregate(pipeline))
    for i, r in enumerate(rank, start=1):
        print(f"  TOP{i}  用户 {r['_id']}：发帖 {r['count']} 条")

    print("\n" + "=" * 50)
    print("【3. 热门帖子：likes > 500，按点赞降序 TOP5】")
    print("=" * 50)
    hot = list(posts.find({"likes": {"$gt": 500}}).sort("likes", -1).limit(5))
    for p in hot:
        print(f"  点赞 {p['likes']}  用户{p['author_id']}  {p['content'][:30]}...")
    print(f"\n共打印 {len(hot)} 条热门帖子")


if __name__ == "__main__":
    print(f"数据库：{db.name}")
    crud_demo()
    aggregation_demo()
    print("\n完成：CRUD 与聚合统计演示结束")
