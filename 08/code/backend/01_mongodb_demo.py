"""Demonstrate CRUD, aggregation and #3 on an initialized database."""
from mongo_config import connect, parser, select_database
from features import CENTER, nearby_users, search_posts, demonstrate_tag_dedup
from analytics import nearby_topics
from presentation import public
import json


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
    cli = parser("在已初始化的库上运行 CRUD 和特色查询演示")
    cli.add_argument("--only", choices=("nearby", "search", "nearby-tags"))
    cli.add_argument("--longitude", type=float, default=CENTER[0])
    cli.add_argument("--latitude", type=float, default=CENTER[1])
    cli.add_argument("--radius", type=float, default=5000)
    cli.add_argument("--limit", type=int, default=10)
    cli.add_argument("--q")
    cli.add_argument("--tag")
    args = cli.parse_args()
    with connect() as client:
        db = select_database(client, args.db)
        if args.only:
            if args.only == "nearby":
                result = nearby_users(db, args.longitude, args.latitude, args.radius, args.limit)
            elif args.only == "search":
                keyword = args.q if args.q is not None else (None if args.tag else "美食")
                result = search_posts(db, keyword, args.limit, args.tag)
            else:
                result = nearby_topics(db, args.longitude, args.latitude, args.radius, args.limit)
            print(json.dumps(public(result), ensure_ascii=False, indent=2))
            return
        if not db.posts.find_one({}, {"_id": 1}):
            raise SystemExit("请先导入数据或运行 08/data/init/01_seed.py")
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
