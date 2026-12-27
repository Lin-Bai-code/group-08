"""Geospatial, weighted text and owner-controlled array operations."""

import math
from datetime import datetime, timezone
from copy import deepcopy
from bson import ObjectId
from validators import coordinates, integer, text, tags as normalize_tags
from presentation import public_user
from business import owned_post
from errors import conflict
from schema import render_content

CENTER = (116.4074, 39.9042)


def distance_m(center, coordinates):
    x1, y1, x2, y2 = map(math.radians, (*center, *coordinates))
    v = (
        math.sin((y2 - y1) / 2) ** 2
        + math.cos(y1) * math.cos(y2) * math.sin((x2 - x1) / 2) ** 2
    )
    return 6371000 * 2 * math.asin(math.sqrt(min(1, v)))


def nearby_users(db, longitude=CENTER[0], latitude=CENTER[1], radius=5000, limit=10):
    longitude, latitude, radius = coordinates(longitude, latitude, radius)
    integer(limit, "limit", 1, 100)
    center = [longitude, latitude]
    rows = list(
        db.users.find(
            {
                "status": {"$ne": "inactive"},
                "location": {
                    "$near": {
                        "$geometry": {"type": "Point", "coordinates": center},
                        "$maxDistance": radius,
                    }
                },
            },
            {
                k: 1
                for k in (
                    "_id",
                    "username",
                    "nickname",
                    "gender",
                    "age",
                    "followers",
                    "location",
                    "status",
                    "bio",
                )
            },
        ).limit(limit)
    )
    for row in rows:
        row["distance_m"] = distance_m(center, row["location"]["coordinates"])
    return [public_user(row) for row in rows]


def search_posts(db, keyword="美食", limit=10, tag=None, page=1):
    integer(limit, "limit", 1, 100)
    integer(page, "page", 1, 100000)
    query = {}
    if keyword is not None:
        query["$text"] = {"$search": text(keyword, "q", 100)}
    if tag is not None:
        query["tags"] = text(tag, "tag", 50).strip()
    projection = {"score": {"$meta": "textScore"}} if keyword is not None else None
    order = (
        [("score", {"$meta": "textScore"}), ("_id", 1)]
        if keyword is not None
        else [("created_at", -1), ("_id", -1)]
    )
    rows = (
        db.posts.find(query, projection)
        .sort(order)
        .skip((page - 1) * limit)
        .limit(limit)
    )
    from posts import public_posts

    return {"total": db.posts.count_documents(query), "items": public_posts(db, rows)}


def change_tags(db, post_id, operator_id, values, remove=False):
    wanted = normalize_tags(values)
    actor, old = owned_post(db, post_id, operator_id)
    for attempt in range(8):
        before = old.get("tags", [])
        after = (
            [x for x in before if x not in wanted]
            if remove
            else before + [x for x in wanted if x not in before]
        )
        if len(after) > 10:
            raise ValueError("最多 10 个标签")
        if after == before:
            return {"matched": 1, "modified": 0, "tags": before}
        query = {"_id": old["_id"], "author_id": actor["_id"], "tags": before}
        update = (
            {"$pull": {"tags": {"$in": wanted}}}
            if remove
            else {"$addToSet": {"tags": {"$each": wanted}}}
        )
        if old.get("schema_version") == 2:
            query["revision"] = old["revision"]
            update["$set"] = {
                "content": render_content(old["body"], after),
                "updated_at": datetime.now(timezone.utc),
            }
            update["$inc"] = {"revision": 1}
        else:
            prefix = " ".join(before) + "  " if before else ""
            if not old["content"].startswith(prefix):
                raise conflict("旧标签前缀无法识别，请先迁移")
            query["content"] = old["content"]
            update["$set"] = {
                "content": (" ".join(after) + "  " if after else "")
                + old["content"][len(prefix) :]
            }
        result = db.posts.update_one(query, update)
        if result.matched_count:
            return {"matched": 1, "modified": 1, "tags": after}
        old = db.posts.find_one({"_id": old["_id"]})
        if old is None:
            from errors import not_found

            raise not_found("帖子不存在")
    raise conflict("并发修改过多，请重新读取后重试")


def add_tag(db, post_id, tag, operator_id=None):
    # All callers, including legacy demonstrations, must identify the actor.
    return change_tags(
        db, post_id, operator_id, tag if isinstance(tag, list) else [tag]
    )


def remove_tag(db, post_id, tag, operator_id=None):
    return change_tags(
        db, post_id, operator_id, tag if isinstance(tag, list) else [tag], True
    )


def demonstrate_tag_dedup(db, post_id, tag="新标签_特色查询"):
    original = db.posts.find_one(
        {"_id": ObjectId(post_id) if isinstance(post_id, str) else post_id}
    )
    if original is None:
        raise ValueError("帖子不存在")
    clone = deepcopy(original)
    clone["_id"] = ObjectId()
    db.posts.insert_one(clone)
    try:
        first = add_tag(db, clone["_id"], tag, clone["author_id"])
        second = add_tag(db, clone["_id"], tag, clone["author_id"])
        expected = 0 if tag in original["tags"] else 1
        return (
            first["modified"] == expected
            and second["modified"] == 0
            and first["tags"] == second["tags"]
        )
    finally:
        db.posts.delete_one({"_id": clone["_id"]})
