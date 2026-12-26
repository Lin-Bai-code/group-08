"""Guarded initialization and the existing CRUD/aggregation/#3 demonstrations."""
from mongo_config import connect, parser, select_database
from indexes import ensure_indexes as create_indexes
from data_model import generate_users, generate_posts, seed_database as seed
from features import nearby_users, search_posts, demonstrate_tag_dedup

DB_NAME = "SocialAppDB"

def ensure_indexes(client, db_name=None):
    return create_indexes(select_database(client, db_name))

def seed_database(client, db_name=None, reset=False, confirmation=None):
    return seed(select_database(client, db_name), reset, confirmation)

def demo_crud(client, db_name=None):
    db = select_database(client, db_name)
    ident = db.users.insert_one({
        "username": "_demo_test_", "age": 22, "followers": 100,
        "location": {"type": "Point", "coordinates": [116.4074, 39.9042]}
    }).inserted_id
    try:
        print("[CREATE/READ]", db.users.find_one({"_id": ident}))
        db.users.update_one({"_id": ident}, {"$set": {"age": 23, "followers": 999}})
        print("[UPDATE]", db.users.find_one({"_id": ident}))
    finally:
        print("[DELETE]", db.users.delete_one({"_id": ident}).deleted_count)

def demo_aggregations(client, db_name=None):
    db = select_database(client, db_name)
    print("[发帖排行]", list(db.posts.aggregate([
        {"$group": {"_id": "$author_id", "post_count": {"$sum": 1}}},
        {"$sort": {"post_count": -1}}, {"$limit": 5}])))
    print("[热门帖子]", list(db.posts.find({"likes": {"$gt": 500}},
        {"likes": 1, "content": 1}).sort("likes", -1).limit(5)))

def demo_nearby_users(client, db_name=None):
    rows = nearby_users(select_database(client, db_name))
    for row in rows:
        print("[附近的人]", row["username"], round(row["distance_m"], 2), "m")
    distances = [row["distance_m"] for row in rows]
    return (len(rows) <= 10 and distances == sorted(distances)
            and all(distance <= 5000 for distance in distances))

def demo_text_search(client, db_name=None):
    result = search_posts(select_database(client, db_name))
    print("[帖子搜索] 命中", result["total"], "按 textScore 非升序展示")
    for row in result["items"]:
        print(row["score"], row["content"][:60])
    scores = [row["score"] for row in result["items"]]
    return result["total"] >= 600 and scores == sorted(scores, reverse=True)

def demo_add_to_set(client, db_name=None):
    db = select_database(client, db_name)
    post = db.posts.find_one({}, {"_id": 1})
    if post is None:
        return False
    return demonstrate_tag_dedup(db, post["_id"])

def main():
    cli = parser("初始化数据，默认保留已有库")
    cli.add_argument("--reset", action="store_true")
    cli.add_argument("--confirm-db")
    cli.add_argument("--demo", action="store_true", help="额外运行 CRUD 和 #3 演示")
    args = cli.parse_args()
    with connect() as client:
        print(seed_database(client, args.db, args.reset, args.confirm_db))
        if args.demo:
            demo_crud(client, args.db)
            demo_aggregations(client, args.db)
            checks = [demo_nearby_users(client, args.db),
                      demo_text_search(client, args.db),
                      demo_add_to_set(client, args.db)]
            print("[#3 验收]", checks)
            if not all(checks):
                raise SystemExit(1)

if __name__ == "__main__":
    main()
