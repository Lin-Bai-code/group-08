"""Read-only model and index inspection."""
from datetime import datetime
from bson import ObjectId
from indexes import verify_indexes

def check_database(db, baseline=False):
    users, posts = list(db.users.find()), list(db.posts.find())
    ids = {u["_id"] for u in users}
    errors = []
    for u in users:
        loc = u.get("location", {})
        coords = loc.get("coordinates", [])
        if (not isinstance(u["_id"], ObjectId) or not isinstance(u.get("username"), str)
                or not isinstance(u.get("age"), int)
                or not isinstance(u.get("followers"), int)
                or loc.get("type") != "Point" or len(coords) != 2
                or not all(isinstance(c, (float, int)) for c in coords)
                or not (-180 <= coords[0] <= 180 and -90 <= coords[1] <= 90)):
            errors.append("非法用户 " + str(u["_id"]))
    for p in posts:
        if (not isinstance(p["_id"], ObjectId) or p.get("author_id") not in ids
                or not isinstance(p.get("author_id"), ObjectId)
                or not isinstance(p.get("content"), str)
                or not isinstance(p.get("likes"), int)
                or not isinstance(p.get("tags"), list)
                or not all(isinstance(t, str) for t in p.get("tags", []))
                or not isinstance(p.get("created_at"), datetime)):
            errors.append("非法帖子 " + str(p["_id"]))
    indexes = verify_indexes(db)
    if not all(indexes.values()):
        errors.append("缺少必需索引")
    hits = db.posts.count_documents({"$text": {"$search": "美食"}}) if indexes["posts.content"] else None
    if baseline and (len(users), len(posts), hits) != (500, 2000, 650):
        errors.append("基准数据必须为 500 用户、2000 帖、650 命中")
    return {"database": db.name, "users": len(users), "posts": len(posts),
            "food_hits": hits, "indexes": indexes, "errors": errors, "ok": not errors}
