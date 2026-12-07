# -*- coding: utf-8 -*-
"""
步骤 1：为 SocialAppDB 的 users / posts 集合建立索引。
对应 issue #1 的验收标准。
索引策略：
  - users.location     2dsphere   支撑 $near 地理空间查询
  - posts.content      text       支撑 $text 文本检索（simple tokenizer，按空格/标点切分）
  - posts.author_id    1          支撑按发帖者聚合
"""

from pymongo import MongoClient, ASCENDING

DB_NAME = "SocialAppDB"

INDEX_SPEC = [
    ("users",  "location",  "2dsphere"),
    ("posts",  "content",   "text"),
    ("posts",  "author_id", ASCENDING),
]


def create_indexes(client):
    db = client[DB_NAME]
    results = []

    for collection_name, field, idx_type in INDEX_SPEC:
        collection = db[collection_name]
        # 先清掉同字段的旧索引，避免重复创建冲突。
        # 注意：text 索引在 list_indexes() 中返回的 key 是
        # {"_fts": "text", "_ftsx": 1}，并不包含原字段名，
        # 因此必须用 "_fts" 判断，否则旧 text 索引永远清理不掉。
        for idx in list(collection.list_indexes()):
            if idx["name"] == "_id_":
                continue
            keys = idx["key"]
            if "_fts" in keys or field in keys:
                collection.drop_index(idx["name"])
                print("  [清理] 已删除旧索引 %s.%s" % (collection_name, idx["name"]))
                break

        # 创建新索引
        idx_info = collection.create_index([(field, idx_type)])
        results.append(idx_info)
        print("  [创建] %s.%s  (index key: %s => %s)" % (collection_name, idx_info, field, idx_type))

    return results


def verify_indexes(client):
    db = client[DB_NAME]
    print("\n索引清单（create_indexes 完成后验证）：")
    for col_name in ["users", "posts"]:
        names = [idx["name"] for idx in db[col_name].list_indexes()]
        print("  %s: %s" % (col_name, names))


def main():
    print("=" * 60)
    print("00_create_index.py  —  为 SocialAppDB 建立索引")
    print("=" * 60)
    client = MongoClient("localhost", 27017, serverSelectionTimeoutMS=3000)
    # ping 一下确认连上
    print(client.admin.command("ping"))

    create_indexes(client)
    verify_indexes(client)

    print("\n✅ 三个索引均已就位。下一步运行: python 08/code/backend/01_mongodb_demo.py")
    client.close()


if __name__ == "__main__":
    main()
