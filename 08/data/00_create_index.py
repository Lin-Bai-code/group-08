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
        # 先清掉同字段的旧索引，避免重复创建冲突
        existing = {idx["name"]: idx for idx in collection.list_indexes()}
        old_key_name = None
        for name, info in existing.items():
            if name == "_id_":
                continue
            keys = list(info["key"].keys())
            if keys and keys[0] == field:
                old_key_name = name
                break
        if old_key_name:
            collection.drop_index(old_key_name)
            print("  [清理] 已删除旧索引 %s.%s" % (collection_name, old_key_name))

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

    print("\n✅ 三个索引均已就位。下一步运行: python 08/code/01_mongodb_demo.py")
    client.close()


if __name__ == "__main__":
    main()
