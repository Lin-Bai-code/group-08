"""The #3 queries shared by demonstrations, HTTP handlers and tests."""
import math
from bson import ObjectId
from validators import coordinates, integer
from presentation import public_user
from errors import conflict

CENTER = (116.4074, 39.9042)

def distance_m(center, coordinates):
    x1, y1, x2, y2 = map(math.radians, (*center, *coordinates))
    value = math.sin((y2-y1)/2)**2 + math.cos(y1)*math.cos(y2)*math.sin((x2-x1)/2)**2
    return 6371000 * 2 * math.asin(math.sqrt(min(1, value)))

def nearby_users(db, longitude=CENTER[0], latitude=CENTER[1], radius=5000, limit=10):
    longitude, latitude, radius = coordinates(longitude, latitude, radius)
    integer(limit, "limit", 1, 100)
    center = [longitude, latitude]
    rows = list(db.users.find({"status": {"$ne": "inactive"}, "location": {"$near": {
        "$geometry": {"type": "Point", "coordinates": center},
        "$maxDistance": radius}}}, {key: 1 for key in (
            "_id", "username", "nickname", "gender", "age", "followers", "location", "status", "bio")}).limit(limit))
    for row in rows:
        row.setdefault("nickname", row["username"])
        row.setdefault("gender", "未填写")
        row["distance_m"] = distance_m(center, row["location"]["coordinates"])
    return [public_user(row) for row in rows]

def search_posts(db, keyword="美食", limit=10):
    if not isinstance(keyword, str) or not keyword.strip() or len(keyword) > 100:
        raise ValueError("关键词长度必须为 1 至 100")
    if not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit 必须为 1 至 100 的整数")
    query = {"$text": {"$search": keyword}}
    rows = list(db.posts.find(query, {"score": {"$meta": "textScore"},
                                     "content": 1, "tags": 1, "author_id": 1, "likes": 1})
                .sort([("score", {"$meta": "textScore"}), ("_id", 1)]).limit(limit))
    return {"total": db.posts.count_documents(query), "items": rows}

def add_tag(db, post_id, tag):
    if not isinstance(tag, str) or not tag.strip() or len(tag) > 50:
        raise ValueError("标签长度必须为 1 至 50")
    if not isinstance(post_id, ObjectId):
        post_id = ObjectId(post_id)
    existing = db.posts.find_one({"_id": post_id}, {"schema_version": 1})
    if existing and existing.get("schema_version") == 2:
        raise conflict("V2 标签写入需使用同步正文及作者校验的业务入口")
    result = db.posts.update_one({"_id": post_id}, {"$addToSet": {"tags": tag}})
    post = db.posts.find_one({"_id": post_id}, {"tags": 1})
    return {"matched": result.matched_count, "modified": result.modified_count,
            "tags": None if post is None else post.get("tags", [])}

def demonstrate_tag_dedup(db, post_id, tag="新标签_特色查询"):
    """Restore only this demonstration's addition. Preserve pre-existing tags."""
    original = db.posts.find_one({"_id": post_id}, {"tags": 1})
    if original is None:
        raise ValueError("帖子不存在")
    before = original.get("tags", [])
    already_present = tag in before
    first = None
    try:
        first = add_tag(db, post_id, tag)
        second = add_tag(db, post_id, tag)
        return (first["matched"] == second["matched"] == 1
                and first["modified"] == (0 if already_present else 1)
                and second["modified"] == 0
                and first["tags"] == second["tags"]
                and first["tags"] == (before if already_present else before + [tag]))
    finally:
        if not already_present and first is not None and first["modified"] == 1:
            db.posts.update_one({"_id": post_id}, {"$pull": {"tags": tag}})
