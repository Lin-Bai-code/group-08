"""Common write preconditions for future users/posts services."""
from errors import conflict, forbidden, not_found
from validators import object_id
from mongo_config import validate_database


def require_v2_database(db):
    validate_database(db.name)
    for collection in (db.users, db.posts):
        if collection.find_one({"schema_version": {"$ne": 2}}, {"_id": 1}) is not None:
            raise conflict("请先完成显式 V2 数据迁移")


def operator(db, operator_id):
    ident = object_id(operator_id, "operator_id")
    user = db.users.find_one({"_id": ident})
    if user is None:
        raise not_found("操作者不存在")
    # Read for every request. A previously checked request may complete after deactivation.
    if user.get("status", "active") != "active":
        raise forbidden("操作者已停用")
    return user


def owned_post(db, post_id, operator_id):
    actor = operator(db, operator_id)
    post = db.posts.find_one({"_id": object_id(post_id, "post_id")})
    if post is None:
        raise not_found("帖子不存在")
    if post["author_id"] != actor["_id"]:
        raise forbidden("只能管理本人发布的帖子")
    return actor, post
