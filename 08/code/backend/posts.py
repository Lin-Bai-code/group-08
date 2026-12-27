"""Persistent post CRUD shared by API and command-line callers."""
from datetime import datetime, timezone
from pymongo import ReturnDocument
from business import require_v2_database, operator, owned_post
from errors import BusinessError, conflict, not_found
from validators import fields, text, tags, object_id, integer
from schema import render_content
from presentation import public_post, public_user

EDITABLE = ("title", "body", "tags")


def _content(payload):
    result = {}
    if "title" in payload:
        result["title"] = text(payload["title"], "title", 200, allow_empty=True)
    if "body" in payload:
        result["body"] = text(payload["body"], "body", 10000)
    if "tags" in payload:
        result["tags"] = tags(payload["tags"])
    return result


def public_posts(db, rows):
    """Batch author display for lists/search, without exposing profile or location."""
    rows = list(rows)
    ids = {row["author_id"] for row in rows}
    authors = {u["_id"]: u for u in db.users.find({"_id": {"$in": list(ids)}},
        {"_id": 1, "username": 1, "nickname": 1, "gender": 1, "status": 1})} if ids else {}
    result = []
    for row in rows:
        item = public_post(row)
        author = authors.get(row["author_id"])
        item["author"] = public_user(author) if author else {
            "_id": row["author_id"], "nickname": "作者不存在"}
        result.append(item)
    return result


def _public(db, row):
    return public_posts(db, [row])[0]


def create_post(db, operator_id, payload):
    require_v2_database(db)
    fields(payload, EDITABLE, ("body",))
    changes = _content(payload)
    actor = operator(db, operator_id)
    now = datetime.now(timezone.utc)
    row = dict(schema_version=2, author_id=actor["_id"], title="", tags=[],
               likes=0, base_likes=0, liked_by=[], revision=0,
               created_at=now, updated_at=now)
    row.update(changes)
    row["content"] = render_content(row["body"], row["tags"])
    row["_id"] = db.posts.insert_one(row).inserted_id
    return _public(db, row)


def get_post(db, post_id):
    row = db.posts.find_one({"_id": object_id(post_id, "post_id")})
    if row is None:
        raise not_found("帖子不存在")
    return _public(db, row)


def list_posts(db, page=1, limit=10, author_id=None):
    integer(page, "page", 1, 100000)
    integer(limit, "limit", 1, 100)
    query = {} if author_id is None else {"author_id": object_id(author_id, "author_id")}
    rows = db.posts.find(query).sort([("created_at", -1), ("_id", -1)]).skip(
        (page - 1) * limit).limit(limit)
    return {"total": db.posts.count_documents(query),
            "items": public_posts(db, rows)}


def update_post(db, post_id, operator_id, payload, revision):
    require_v2_database(db)
    fields(payload, EDITABLE)
    if not payload:
        raise BusinessError("没有需要修改的帖子字段")
    integer(revision, "revision", 0, 2**63-2)
    changes = _content(payload)
    actor, old = owned_post(db, post_id, operator_id)
    if old["revision"] != revision:
        raise conflict("帖子已修改，请重新读取后重试")
    merged = dict(old, **changes)
    changes["content"] = render_content(merged["body"], merged["tags"])
    changes["updated_at"] = datetime.now(timezone.utc)
    result = db.posts.update_one({"_id": old["_id"], "author_id": actor["_id"],
        "revision": revision}, {"$set": changes, "$inc": {"revision": 1}})
    if result.matched_count != 1:
        raise conflict("帖子已修改或删除，请重新读取后重试")
    return get_post(db, old["_id"])


def delete_post(db, post_id, operator_id):
    require_v2_database(db)
    actor, old = owned_post(db, post_id, operator_id)
    result = db.posts.delete_one({"_id": old["_id"], "author_id": actor["_id"],
                                 "revision": old["revision"]})
    if result.deleted_count != 1:
        raise conflict("帖子已修改或删除，请重新读取后重试")
    return {"deleted": 1, "post_id": old["_id"]}


def set_liked(db, post_id, operator_id, liked):
    """One conditional document update maintains the user set and total together."""
    require_v2_database(db)
    if type(liked) is not bool:
        raise BusinessError("liked 必须为布尔值")
    actor = operator(db, operator_id)
    ident = object_id(post_id, "post_id")
    query = {"_id": ident, "schema_version": 2,
             "liked_by": {"$ne": actor["_id"]} if liked else actor["_id"]}
    mutation = {"$addToSet" if liked else "$pull": {"liked_by": actor["_id"]},
                "$inc": {"likes": 1 if liked else -1}}
    row = db.posts.find_one_and_update(query, mutation, return_document=ReturnDocument.AFTER,
                                     projection={"likes": 1, "liked_by": 1})
    modified = int(row is not None)
    if row is None:
        row = db.posts.find_one({"_id": ident}, {"likes": 1, "liked_by": 1})
        if row is None:
            raise not_found("帖子不存在")
    return {"post_id": ident, "likes": row["likes"], "modified": modified,
            "liked": actor["_id"] in row["liked_by"]}
